import { generateEAN13SVG } from "@/lib/barcodeGenerator";
import { Printer, Star, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";

type Product = {
    id: string;
    name: string;
    sku: string;
    barcodes?: { id: string; barcode: string; is_primary?: boolean }[];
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
            // Prefer the primary barcode, fall back to first
            const primary = product.barcodes?.find((b) => b.is_primary);
            const firstBarcode = primary?.barcode || product.barcodes?.[0]?.barcode || "";
            setSelectedBarcode(firstBarcode);
            setQuantity(30);
            setLabelSize("small");
            setShowText(true);
            setShowName(false);
            setShowPrice(false);
            setPrice("");
        }
    }, [isOpen, product]);

    if (!isOpen || !product) return null;

    if (!product.barcodes || product.barcodes.length === 0) {
        return (
            <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
                <div className="bg-white rounded-xl shadow-xl w-full max-w-md p-6">
                    <div className="flex justify-between items-start mb-4">
                        <h2 className="text-lg font-bold text-slate-900">
                            No Barcodes Found
                        </h2>
                        <button
                            onClick={onClose}
                            className="p-1 text-slate-400 hover:text-slate-700"
                        >
                            <X size={20} />
                        </button>
                    </div>

                    <p className="text-sm text-slate-600 mb-4">
                        This product doesn't have any barcodes yet.
                        Edit the product to add one first.
                    </p>

                    <button
                        onClick={onClose}
                        className="w-full py-2 bg-blue-600 text-white rounded-lg text-sm font-bold hover:bg-blue-700"
                    >
                        Close
                    </button>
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

    const handlePrint = () => {
        const printContent = printRef.current;

        if (!printContent || !selectedBarcode) {
            alert("Please select a valid barcode before printing.");
            return;
        }

        window.print();
    };

    return (
        <>
            <style>{`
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
            `}</style>

            {/* SCREEN MODAL */}
            <div className="barcode-modal-screen fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
                <div className="bg-white rounded-xl shadow-xl w-full max-w-5xl max-h-[90vh] flex flex-col">

                    <div className="p-4 border-b border-slate-200 flex justify-between items-center">
                        <div>
                            <h2 className="text-lg font-bold text-slate-900">
                                Print Barcode Labels
                            </h2>
                            <p className="text-xs text-slate-500">
                                {product.name} · {product.sku}
                            </p>
                        </div>

                        <button
                            onClick={onClose}
                            className="p-1 text-slate-400 hover:text-slate-700"
                        >
                            <X size={20} />
                        </button>
                    </div>

                    <div className="flex-1 flex overflow-hidden">
                        <div className="w-80 shrink-0 border-r border-slate-200 p-4 space-y-4 overflow-y-auto">
                            <div>
                                <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-2">
                                    Barcode
                                </label>

                                <select
                                    value={selectedBarcode}
                                    onChange={(e) => setSelectedBarcode(e.target.value)}
                                    className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm font-mono"
                                >
                                    {product.barcodes.map((b) => (
                                        <option key={b.id} value={b.barcode}>
                                            {b.barcode}{b.is_primary ? "  (Primary)" : ""}
                                        </option>
                                    ))}
                                </select>

                                {product.barcodes.find((b) => b.barcode === selectedBarcode)?.is_primary && (
                                    <p className="text-[10px] text-emerald-600 font-semibold mt-1 flex items-center gap-1">
                                        <Star size={10} fill="currentColor" /> Primary barcode — printed on labels
                                    </p>
                                )}
                            </div>

                            <div>
                                <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-2">
                                    Number of Labels
                                </label>

                                <input
                                    type="number"
                                    min={1}
                                    max={200}
                                    value={quantity}
                                    onChange={(e) =>
                                        setQuantity(
                                            Math.max(
                                                1,
                                                Math.min(
                                                    200,
                                                    parseInt(e.target.value) || 1
                                                )
                                            )
                                        )
                                    }
                                    className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                                />

                                <p className="text-[10px] text-slate-500 mt-1">
                                    Maximum 200 labels per print.
                                </p>
                            </div>

                            <div>
                                <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-2">
                                    Label Size
                                </label>

                                <select
                                    value={labelSize}
                                    onChange={(e) =>
                                        setLabelSize(e.target.value as LabelSize)
                                    }
                                    className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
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

                            <div className="space-y-2">
                                <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider">
                                    Show on Label
                                </label>

                                <label className="flex items-center gap-2 text-sm">
                                    <input
                                        type="checkbox"
                                        checked={showText}
                                        onChange={(e) =>
                                            setShowText(e.target.checked)
                                        }
                                    />
                                    Barcode digits
                                </label>

                                <label className="flex items-center gap-2 text-sm">
                                    <input
                                        type="checkbox"
                                        checked={showName}
                                        onChange={(e) =>
                                            setShowName(e.target.checked)
                                        }
                                    />
                                    Product name
                                </label>

                                <label className="flex items-center gap-2 text-sm">
                                    <input
                                        type="checkbox"
                                        checked={showPrice}
                                        onChange={(e) =>
                                            setShowPrice(e.target.checked)
                                        }
                                    />
                                    Price
                                </label>

                                {showPrice && (
                                    <input
                                        type="text"
                                        value={price}
                                        onChange={(e) =>
                                            setPrice(e.target.value)
                                        }
                                        placeholder="e.g. KES 70.00"
                                        className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-xs"
                                    />
                                )}
                            </div>
                        </div>

                        <div className="flex-1 overflow-y-auto p-4 bg-slate-100">
                            <div className="mb-2 text-xs text-slate-500 text-center">
                                Preview — {quantity} label
                                {quantity !== 1 ? "s" : ""} will print
                            </div>

                            <div
                                className="grid gap-2 mx-auto"
                                style={{
                                    gridTemplateColumns: `repeat(auto-fill, ${size.w + 2}mm)`,
                                    justifyContent: "center",
                                }}
                            >
                                {Array.from({
                                    length: Math.min(quantity, 200),
                                }).map((_, i) => (
                                    <div
                                        key={i}
                                        className="bg-white border border-slate-300 rounded-sm flex flex-col items-center justify-center overflow-hidden"
                                        style={{
                                            width: `${size.w}mm`,
                                            height: `${size.h}mm`,
                                            padding: "1mm",
                                        }}
                                    >
                                        {showName && (
                                            <div
                                                className="text-center font-semibold"
                                                style={{
                                                    fontSize: "2.2mm",
                                                    lineHeight: 1.1,
                                                    marginBottom: "0.3mm",
                                                }}
                                            >
                                                {product.name.length > 22
                                                    ? product.name.substring(0, 22) + "…"
                                                    : product.name}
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
                                            <div
                                                className="text-center font-bold"
                                                style={{
                                                    fontSize: "2.2mm",
                                                    lineHeight: 1.1,
                                                }}
                                            >
                                                {price}
                                            </div>
                                        )}
                                    </div>
                                ))}
                            </div>
                        </div>
                    </div>

                    <div className="p-4 border-t border-slate-200 flex justify-end gap-2">
                        <button
                            onClick={onClose}
                            className="px-4 py-2 text-sm font-medium text-slate-600 bg-white border border-slate-300 rounded-lg hover:bg-slate-50"
                        >
                            Cancel
                        </button>

                        <button
                            onClick={handlePrint}
                            disabled={!selectedBarcode}
                            className="px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-lg hover:bg-blue-700 disabled:opacity-50 flex items-center gap-2"
                        >
                            <Printer size={16} />
                            Print {quantity} Labels
                        </button>
                    </div>
                </div>
            </div>

            <div
                ref={printRef}
                className="barcode-print-document"
            >
                {Array.from({
                    length: Math.min(quantity, 200),
                }).map((_, i) => (
                    <div
                        key={i}
                        className="barcode-print-label"
                    >
                        {showName && (
                            <div className="barcode-print-name">
                                {product.name.length > 22
                                    ? product.name.substring(0, 22) + "…"
                                    : product.name}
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