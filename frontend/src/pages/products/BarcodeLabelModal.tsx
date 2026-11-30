
import { generateEAN13SVG } from "@/lib/barcodeGenerator";
import { Barcode, Printer, Star, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import "./BarcodeLabelModal.css";

type Product = {
    id: string;
    name: string;
    sku: string;
    barcodes?: {
        id: string;
        barcode: string;
        is_primary?: boolean;
    }[];
};

interface BarcodeLabelModalProps {
    isOpen: boolean;
    onClose: () => void;
    product: Product | null;
}

type LabelSize = "small" | "medium" | "large";

const LABEL_SIZES: Record<
    LabelSize,
    { w: number; h: number; name: string }
> = {
    small: { w: 38, h: 20, name: "Small (38 × 20 mm)" },
    medium: { w: 50, h: 30, name: "Medium (50 × 30 mm)" },
    large: { w: 60, h: 40, name: "Large (60 × 40 mm)" },
};

export default function BarcodeLabelModal({
    isOpen,
    onClose,
    product,
}: BarcodeLabelModalProps) {
    const [selectedBarcode, setSelectedBarcode] = useState("");
    const [quantity, setQuantity] = useState(30);
    const [labelSize, setLabelSize] = useState<LabelSize>("small");
    const [showText, setShowText] = useState(true);
    const [showName, setShowName] = useState(false);
    const [showPrice, setShowPrice] = useState(false);
    const [price, setPrice] = useState("");

    const printRef = useRef<HTMLDivElement>(null);

    useEffect(() => {
        if (isOpen && product) {
            const primary = product.barcodes?.find((b) => b.is_primary);
            const firstBarcode =
                primary?.barcode || product.barcodes?.[0]?.barcode || "";

            setSelectedBarcode(firstBarcode);
            setQuantity(30);
            setLabelSize("small");
            setShowText(true);
            setShowName(false);
            setShowPrice(false);
            setPrice("");
        }
    }, [isOpen, product]);

    useEffect(() => {
        if (!isOpen) return;

        const handleEscape = (event: KeyboardEvent) => {
            if (event.key === "Escape") {
                onClose();
            }
        };

        window.addEventListener("keydown", handleEscape);

        return () => {
            window.removeEventListener("keydown", handleEscape);
        };
    }, [isOpen, onClose]);

    if (!isOpen || !product) return null;

    const barcodes = product.barcodes || [];

    if (barcodes.length === 0) {
        return (
            <div className="barcode-modal-screen">
                <div className="barcode-empty-modal">
                    <div className="barcode-modal-header">
                        <div>
                            <h2>No Barcodes Found</h2>
                            <p>{product.name}</p>
                        </div>

                        <button
                            type="button"
                            onClick={onClose}
                            className="barcode-close-button"
                            aria-label="Close modal"
                        >
                            <X size={20} />
                        </button>
                    </div>

                    <div className="barcode-empty-content">
                        <Barcode size={42} />
                        <p>
                            This product doesn't have any barcodes yet.
                            Edit the product to add one first.
                        </p>
                    </div>

                    <div className="barcode-empty-footer">
                        <button
                            type="button"
                            onClick={onClose}
                            className="barcode-primary-button"
                        >
                            Close
                        </button>
                    </div>
                </div>
            </div>
        );
    }

    const size = LABEL_SIZES[labelSize];

    const barcodeSvg = selectedBarcode
        ? generateEAN13SVG(
            selectedBarcode,
            size.w - 2,
            size.h * 0.55,
            showText
        )
        : "";

    const selectedBarcodeData = barcodes.find(
        (barcode) => barcode.barcode === selectedBarcode
    );

    const safeQuantity = Math.max(1, Math.min(200, quantity));

    const displayProductName =
        product.name.length > 22
            ? product.name.substring(0, 22) + "…"
            : product.name;

    const handleQuantityChange = (
        event: React.ChangeEvent<HTMLInputElement>
    ) => {
        const value = event.target.value;

        if (value === "") {
            setQuantity(1);
            return;
        }

        const parsed = parseInt(value, 10);

        if (!Number.isNaN(parsed)) {
            setQuantity(Math.max(1, Math.min(200, parsed)));
        }
    };

    const handlePrint = () => {
        if (!printRef.current || !selectedBarcode || !barcodeSvg) {
            alert("Please select a valid barcode before printing.");
            return;
        }

        window.print();
    };

    return (
        <>
            {/* PRINT STYLES */}
            <style>
                {`
          .barcode-print-document {
            display: none;
          }

          @media print {
            @page {
              size: A4 portrait;
              margin: 8mm;
            }

            html,
            body {
              width: 100% !important;
              height: auto !important;
              min-height: 0 !important;
              margin: 0 !important;
              padding: 0 !important;
              background: white !important;
              overflow: visible !important;
            }

            body * {
              visibility: hidden !important;
            }

            .barcode-modal-screen {
              display: none !important;
            }

            .barcode-print-document,
            .barcode-print-document * {
              visibility: visible !important;
            }

            .barcode-print-document {
              display: grid !important;
              position: absolute !important;
              left: 0 !important;
              top: 0 !important;
              width: 100% !important;
              height: auto !important;
              padding: 0 !important;
              margin: 0 !important;
              background: white !important;
              overflow: visible !important;
              grid-template-columns: repeat(
                auto-fill,
                ${size.w}mm
              ) !important;
              justify-content: start !important;
              align-content: start !important;
              gap: 2mm !important;
            }

            .barcode-print-label {
              display: flex !important;
              flex-direction: column !important;
              align-items: center !important;
              justify-content: center !important;
              width: ${size.w}mm !important;
              height: ${size.h}mm !important;
              box-sizing: border-box !important;
              padding: 1mm !important;
              margin: 0 !important;
              overflow: hidden !important;
              background: white !important;
              border: 0.2mm solid #ccc !important;
              border-radius: 0 !important;
              break-inside: avoid !important;
              page-break-inside: avoid !important;
              color: black !important;
            }

            .barcode-print-label svg {
              display: block !important;
              max-width: 100% !important;
              height: auto !important;
            }

            .barcode-print-name {
              font-size: 2.2mm !important;
              line-height: 1.1 !important;
              text-align: center !important;
              font-weight: 600 !important;
              color: black !important;
            }

            .barcode-print-price {
              font-size: 2.2mm !important;
              line-height: 1.1 !important;
              font-weight: bold !important;
              color: black !important;
            }

            * {
              -webkit-print-color-adjust: exact !important;
              print-color-adjust: exact !important;
            }
          }
        `}
            </style>

            {/* SCREEN MODAL */}
            <div
                className="barcode-modal-screen"
                onMouseDown={(event) => {
                    if (event.target === event.currentTarget) {
                        onClose();
                    }
                }}
            >
                <div
                    className="barcode-modal-dialog"
                    onMouseDown={(event) => event.stopPropagation()}
                >
                    {/* HEADER */}
                    <div className="barcode-modal-header">
                        <div className="barcode-modal-heading">
                            <div className="barcode-heading-icon">
                                <Barcode size={20} />
                            </div>

                            <div>
                                <h2>Print Barcode Labels</h2>
                                <p>
                                    {product.name} · {product.sku}
                                </p>
                            </div>
                        </div>

                        <button
                            type="button"
                            onClick={onClose}
                            className="barcode-close-button"
                            aria-label="Close modal"
                        >
                            <X size={20} />
                        </button>
                    </div>

                    {/* MAIN CONTENT */}
                    <div className="barcode-modal-body">
                        {/* SETTINGS */}
                        <aside className="barcode-settings-panel">
                            <div className="barcode-setting-group">
                                <label htmlFor="barcode-select">
                                    Barcode
                                </label>

                                <select
                                    id="barcode-select"
                                    value={selectedBarcode}
                                    onChange={(event) =>
                                        setSelectedBarcode(event.target.value)
                                    }
                                    className="barcode-form-control barcode-monospace"
                                >
                                    {barcodes.map((barcode) => (
                                        <option
                                            key={barcode.id}
                                            value={barcode.barcode}
                                        >
                                            {barcode.barcode}
                                            {barcode.is_primary ? " (Primary)" : ""}
                                        </option>
                                    ))}
                                </select>

                                {selectedBarcodeData?.is_primary && (
                                    <p className="barcode-primary-note">
                                        <Star size={11} fill="currentColor" />
                                        Primary barcode selected
                                    </p>
                                )}
                            </div>

                            <div className="barcode-setting-group">
                                <label htmlFor="barcode-quantity">
                                    Number of Labels
                                </label>

                                <input
                                    id="barcode-quantity"
                                    type="number"
                                    min={1}
                                    max={200}
                                    value={quantity}
                                    onChange={handleQuantityChange}
                                    className="barcode-form-control"
                                />

                                <p className="barcode-field-help">
                                    Maximum 200 labels per print.
                                </p>
                            </div>

                            <div className="barcode-setting-group">
                                <label htmlFor="barcode-size">
                                    Label Size
                                </label>

                                <select
                                    id="barcode-size"
                                    value={labelSize}
                                    onChange={(event) =>
                                        setLabelSize(event.target.value as LabelSize)
                                    }
                                    className="barcode-form-control"
                                >
                                    {(Object.keys(LABEL_SIZES) as LabelSize[]).map(
                                        (key) => (
                                            <option key={key} value={key}>
                                                {LABEL_SIZES[key].name}
                                            </option>
                                        )
                                    )}
                                </select>
                            </div>

                            <div className="barcode-setting-group">
                                <label>Show on Label</label>

                                <div className="barcode-checkbox-list">
                                    <label className="barcode-checkbox-option">
                                        <input
                                            type="checkbox"
                                            checked={showText}
                                            onChange={(event) =>
                                                setShowText(event.target.checked)
                                            }
                                        />
                                        <span>Barcode digits</span>
                                    </label>

                                    <label className="barcode-checkbox-option">
                                        <input
                                            type="checkbox"
                                            checked={showName}
                                            onChange={(event) =>
                                                setShowName(event.target.checked)
                                            }
                                        />
                                        <span>Product name</span>
                                    </label>

                                    <label className="barcode-checkbox-option">
                                        <input
                                            type="checkbox"
                                            checked={showPrice}
                                            onChange={(event) =>
                                                setShowPrice(event.target.checked)
                                            }
                                        />
                                        <span>Price</span>
                                    </label>
                                </div>

                                {showPrice && (
                                    <input
                                        type="text"
                                        value={price}
                                        onChange={(event) => setPrice(event.target.value)}
                                        placeholder="e.g. KES 70.00"
                                        className="barcode-form-control barcode-price-input"
                                    />
                                )}
                            </div>
                        </aside>

                        {/* PREVIEW */}
                        <section className="barcode-preview-panel">
                            <div className="barcode-preview-heading">
                                <div>
                                    <h3>Label Preview</h3>
                                    <p>
                                        {safeQuantity} label
                                        {safeQuantity !== 1 ? "s" : ""} will print
                                    </p>
                                </div>

                                <span className="barcode-preview-size">
                                    {size.w} × {size.h} mm
                                </span>
                            </div>

                            <div className="barcode-preview-scroll">
                                <div
                                    className="barcode-preview-grid"
                                    style={{
                                        gridTemplateColumns: `repeat(auto-fill, ${size.w + 2}mm)`,
                                    }}
                                >
                                    {Array.from({ length: safeQuantity }).map((_, index) => (
                                        <div
                                            key={index}
                                            className="barcode-preview-label"
                                            style={{
                                                width: `${size.w}mm`,
                                                height: `${size.h}mm`,
                                                padding: "1mm",
                                            }}
                                        >
                                            {showName && (
                                                <div className="barcode-preview-name">
                                                    {displayProductName}
                                                </div>
                                            )}

                                            <div
                                                className="barcode-preview-svg"
                                                style={{
                                                    width: `${size.w - 2}mm`,
                                                }}
                                                dangerouslySetInnerHTML={{
                                                    __html: barcodeSvg,
                                                }}
                                            />

                                            {showPrice && price && (
                                                <div className="barcode-preview-price">
                                                    {price}
                                                </div>
                                            )}
                                        </div>
                                    ))}
                                </div>
                            </div>
                        </section>
                    </div>

                    {/* FOOTER */}
                    <div className="barcode-modal-footer">
                        <button
                            type="button"
                            onClick={onClose}
                            className="barcode-cancel-button"
                        >
                            Cancel
                        </button>

                        <button
                            type="button"
                            onClick={handlePrint}
                            disabled={!selectedBarcode || !barcodeSvg}
                            className="barcode-print-button"
                        >
                            <Printer size={17} />
                            Print {safeQuantity} Labels
                        </button>
                    </div>
                </div>
            </div>

            {/* PRINT DOCUMENT */}
            <div
                ref={printRef}
                className="barcode-print-document"
            >
                {Array.from({ length: safeQuantity }).map((_, index) => (
                    <div
                        key={index}
                        className="barcode-print-label"
                    >
                        {showName && (
                            <div className="barcode-print-name">
                                {displayProductName}
                            </div>
                        )}

                        <div
                            style={{
                                width: `${size.w - 2}mm`,
                            }}
                            dangerouslySetInnerHTML={{
                                __html: barcodeSvg,
                            }}
                        />

                        {showPrice && price && (
                            <div className="barcode-print-price">
                                {price}
                            </div>
                        )}
                    </div>
                ))}
            </div>
        </>
    );
}
