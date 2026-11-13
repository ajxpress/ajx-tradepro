"""
Tests for StockService, CostingService, and InventoryReportService.
"""
import pytest
from decimal import Decimal
from sqlalchemy.orm import Session

from app.models.enums import (
    MovementType,
    UnitOfMeasure,
    SerialStatus,
)
from app.models.product import Product
from app.models.serial_number import SerialNumber
from app.models.inventory_movement import InventoryMovement
from app.services.stock import StockService
from app.services.costing import CostingService
from app.services.inventory_report import InventoryReportService


@pytest.fixture
def test_branch_and_product(db: Session, two_orgs_with_owners):
    """Helper fixture: creates a branch and a product for testing."""
    org, owner = two_orgs_with_owners[0]
    
    from app.models.branch import Branch
    branch = Branch(
        organization_id=org.id,
        name="Test Branch",
        code="TEST-BR",
        is_active=True,
    )
    db.add(branch)
    db.flush()

    # Product: Green Cable (1 Roll = 100m, cost 8000 per roll)
    product = Product(
        organization_id=org.id,
        name="Test Cable",
        sku="TEST-CABLE",
        base_unit=UnitOfMeasure.M,
        buying_unit_name="Roll",
        units_per_buying_unit=Decimal("100"),
        buying_cost_per_unit=Decimal("8000.00"),
        stock_quantity_base_units=Decimal("0"),
    )
    db.add(product)
    db.commit()
    
    return org, branch, product


def test_carton_to_piece_sale(db: Session, test_branch_and_product):
    """
    Scenario: Buy 10 cartons of bulbs (24 pcs each), sell 1 piece.
    Expected: Stock goes from 240 to 239, cost per base unit is correct.
    """
    org, branch, _ = test_branch_and_product
    
    # Create bulb product
    bulb = Product(
        organization_id=org.id,
        name="Test Bulb",
        sku="TEST-BULB",
        base_unit=UnitOfMeasure.PCS,
        buying_unit_name="Carton",
        units_per_buying_unit=Decimal("24"),
        buying_cost_per_unit=Decimal("1200.00"), # 50 per piece
        stock_quantity_base_units=Decimal("0"),
    )
    db.add(bulb)
    db.commit()

    # 1. Receive 10 cartons (240 base units)
    # Cost per base unit = 1200 / 24 = 50.00
    StockService.record_grn(
        db=db, organization_id=org.id, branch_id=branch.id,
        product_id=bulb.id, quantity=Decimal("240"), 
        cost_per_base_unit=Decimal("50.00"), purchase_id=org.id
    )
    db.commit()
    
    # Verify stock is 240
    db.refresh(bulb)
    assert bulb.stock_quantity_base_units == Decimal("240")

    # 2. Sell 1 piece (base unit)
    # In a real system, record_sale() calculates this from the tier
    StockService._record_movement(
        db=db, organization_id=org.id, branch_id=branch.id,
        product=bulb, movement_type=MovementType.SALE,
        qty_change=Decimal("-1"), cost_per_base_unit=Decimal("50.00")
    )
    db.commit()

    # Verify stock is 239
    db.refresh(bulb)
    assert bulb.stock_quantity_base_units == Decimal("239")
    
    # Verify ledger matches cache
    ledger_qty = InventoryReportService.on_hand(db, bulb.id)
    assert ledger_qty == Decimal("239")


def test_roll_to_meter_sale(db: Session, test_branch_and_product):
    """
    Scenario: Buy 1 Roll (100m), sell 20m.
    Expected: Stock goes from 100 to 80, cost per base unit is 80.
    """
    org, branch, cable = test_branch_and_product

    # 1. Receive 1 Roll (100m) at 8000
    # Cost per base unit = 8000 / 100 = 80
    StockService.record_grn(
        db=db, organization_id=org.id, branch_id=branch.id,
        product_id=cable.id, quantity=Decimal("100"), 
        cost_per_base_unit=Decimal("80.00"), purchase_id=org.id
    )
    db.commit()

    db.refresh(cable)
    assert cable.stock_quantity_base_units == Decimal("100")

    # 2. Sell 20m
    StockService._record_movement(
        db=db, organization_id=org.id, branch_id=branch.id,
        product=cable, movement_type=MovementType.SALE,
        qty_change=Decimal("-20"), cost_per_base_unit=Decimal("80.00")
    )
    db.commit()

    db.refresh(cable)
    assert cable.stock_quantity_base_units == Decimal("80")


def test_weighted_average_costing(db: Session, test_branch_and_product):
    """
    Scenario: Buy 100m at 80, then buy 100m at 120.
    Expected new average cost: ((100*80) + (100*120)) / 200 = 100.
    """
    org, branch, cable = test_branch_and_product

    # 1. First GRN: 100m @ 80
    StockService.record_grn(
        db=db, organization_id=org.id, branch_id=branch.id,
        product_id=cable.id, quantity=Decimal("100"), 
        cost_per_base_unit=Decimal("80.00"), purchase_id=org.id
    )
    db.commit()
    
    # 2. Calculate new average after second GRN
    new_avg = CostingService.calculate_new_weighted_average(
        current_qty=Decimal("100"),
        current_avg_cost=Decimal("80.00"),
        incoming_qty=Decimal("100"),
        incoming_unit_cost=Decimal("120.00"),
    )
    
    assert new_avg == Decimal("100.000000")


def test_insufficient_stock_raises_error(db: Session, test_branch_and_product):
    """
    Scenario: Try to sell 10m of a 0-stock cable.
    Expected: ValueError raised, no partial state.
    """
    org, branch, cable = test_branch_and_product

    with pytest.raises(ValueError, match="Insufficient stock"):
        StockService._record_movement(
            db=db, organization_id=org.id, branch_id=branch.id,
            product=cable, movement_type=MovementType.SALE,
            qty_change=Decimal("-10"), cost_per_base_unit=Decimal("80.00")
        )
    
    db.rollback()
    db.refresh(cable)
    assert cable.stock_quantity_base_units == Decimal("0")


def test_reconcile_all_finds_no_drift(db: Session, test_branch_and_product):
    """
    Scenario: Perform some movements, then run reconcile_all().
    Expected: Zero drift detected.
    """
    org, branch, cable = test_branch_and_product

    # Receive 100m
    StockService.record_grn(
        db=db, organization_id=org.id, branch_id=branch.id,
        product_id=cable.id, quantity=Decimal("100"), 
        cost_per_base_unit=Decimal("80.00"), purchase_id=org.id
    )
    db.commit()

    # Sell 20m
    StockService._record_movement(
        db=db, organization_id=org.id, branch_id=branch.id,
        product=cable, movement_type=MovementType.SALE,
        qty_change=Decimal("-20"), cost_per_base_unit=Decimal("80.00")
    )
    db.commit()

    # Reconcile
    drifts = InventoryReportService.reconcile_all(db, org.id)
    assert len(drifts) == 0, f"Expected 0 drifts, got: {drifts}"


def test_reconcile_fixes_cache_drift(db: Session, test_branch_and_product):
    """
    Scenario: Manually corrupt the cache, then run reconcile_all().
    Expected: Cache is corrected to match ledger.
    """
    org, branch, cable = test_branch_and_product

    # Receive 100m (Ledger = 100)
    StockService.record_grn(
        db=db, organization_id=org.id, branch_id=branch.id,
        product_id=cable.id, quantity=Decimal("100"), 
        cost_per_base_unit=Decimal("80.00"), purchase_id=org.id
    )
    db.commit()

    # Manually corrupt the cache
    cable.stock_quantity_base_units = Decimal("999")
    db.commit()

    # Reconcile
    drifts = InventoryReportService.reconcile_all(db, org.id)
    
    # Verify drift was detected and fixed
    assert len(drifts) == 1
    assert drifts[0]["drift"] == "-899.000000"
    
    db.refresh(cable)
    assert cable.stock_quantity_base_units == Decimal("100")