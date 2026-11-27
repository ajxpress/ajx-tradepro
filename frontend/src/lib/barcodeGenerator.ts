/**
 * EAN-13 Barcode SVG Generator
 * 
 * Pure TypeScript. No external dependencies.
 * Renders a scannable EAN-13 barcode as an SVG string.
 * 
 * Usage:
 *   const svg = generateEAN13SVG("2001234567890", 60, 20);
 *   // Then render via dangerouslySetInnerHTML or export as image.
 */

// Standard EAN-13 encoding tables
const L_PATTERNS: Record<string, string> = {
    "0": "0001101", "1": "0011001", "2": "0010011", "3": "0111101",
    "4": "0100011", "5": "0110001", "6": "0101111", "7": "0111011",
    "8": "0110111", "9": "0001011",
};

const R_PATTERNS: Record<string, string> = {
    "0": "1110010", "1": "1100110", "2": "1101100", "3": "1000010",
    "4": "1011100", "5": "1001110", "6": "1010000", "7": "1000100",
    "8": "1001000", "9": "1110100",
};

// The 6 patterns used for the left half, chosen by the leading digit
const PARITY: Record<string, string[]> = {
    "0": ["L", "L", "L", "L", "L", "L"],
    "1": ["L", "L", "G", "L", "G", "G"],
    "2": ["L", "L", "G", "G", "L", "G"],
    "3": ["L", "L", "G", "G", "G", "L"],
    "4": ["L", "G", "L", "L", "G", "G"],
    "5": ["L", "G", "G", "L", "L", "G"],
    "6": ["L", "G", "G", "G", "L", "L"],
    "7": ["L", "G", "L", "G", "L", "G"],
    "8": ["L", "G", "L", "G", "G", "L"],
    "9": ["L", "G", "G", "L", "G", "L"],
};

// G-pattern is the inverse of the corresponding L pattern, reversed
function gPattern(digit: string): string {
    const l = L_PATTERNS[digit];
    return l.split("").reverse().map(b => b === "0" ? "1" : "0").join("");
}

/**
 * Compute the correct EAN-13 check digit for a 12-digit string.
 */
export function computeEAN13CheckDigit(digits12: string): number {
    let sum = 0;
    for (let i = 0; i < 12; i++) {
        const d = parseInt(digits12[i], 10);
        sum += i % 2 === 0 ? d : d * 3;
    }
    return (10 - (sum % 10)) % 10;
}

/**
 * Generate a random valid EAN-13 barcode.
 * Prefix "200" is reserved for internal store use.
 */
export function generateEAN13(): string {
    let digits = "200";
    for (let i = 0; i < 9; i++) {
        digits += Math.floor(Math.random() * 10).toString();
    }
    return digits + computeEAN13CheckDigit(digits).toString();
}

/**
 * Render an EAN-13 barcode as an SVG string.
 *
 * @param code         13-digit EAN code (must be valid)
 * @param width        Total width in mm (default: 40mm - thermal label friendly)
 * @param height       Bar height in mm (default: 14mm)
 * @param showText     Show the digits below (default: true)
 */
export function generateEAN13SVG(
    code: string,
    width = 40,
    height = 14,
    showText = true
): string {
    if (!/^\d{13}$/.test(code)) {
        throw new Error("EAN-13 requires exactly 13 digits");
    }

    // Verify check digit
    const expected = computeEAN13CheckDigit(code.slice(0, 12));
    if (parseInt(code[12], 10) !== expected) {
        // Not fatal — some store-generated codes may not match
        console.warn(`EAN-13 check digit mismatch for ${code}`);
    }

    // Build the binary pattern
    // Start guard: 101
    // Left 6 digits: encoded using PARITY[code[0]]
    // Center guard: 01010
    // Right 6 digits: R-pattern
    // End guard: 101

    const leadingDigit = code[0];
    const parity = PARITY[leadingDigit] || PARITY["0"];

    let binary = "101"; // start guard

    // Left half (6 digits: code[1] through code[6])
    for (let i = 0; i < 6; i++) {
        const digit = code[i + 1];
        if (parity[i] === "L") {
            binary += L_PATTERNS[digit];
        } else {
            binary += gPattern(digit);
        }
    }

    binary += "01010"; // center guard

    // Right half (6 digits: code[7] through code[12])
    for (let i = 7; i < 13; i++) {
        binary += R_PATTERNS[code[i]];
    }

    binary += "101"; // end guard

    // Now render each bit as a bar (1) or space (0)
    // Total bits = 95 for EAN-13
    const totalBits = binary.length; // 95
    const barsWidth = width;
    const barWidth = barsWidth / totalBits;
    const textHeight = showText ? 3 : 0;
    const totalHeight = height + textHeight;

    let bars = "";
    let x = 0;
    let currentBit = binary[0];
    let currentRunLength = 1;

    for (let i = 1; i < totalBits; i++) {
        if (binary[i] === currentBit) {
            currentRunLength++;
        } else {
            // Flush the run
            if (currentBit === "1") {
                bars += `<rect x="${x.toFixed(4)}" y="0" width="${(currentRunLength * barWidth).toFixed(4)}" height="${height}" fill="black"/>`;
            }
            x += currentRunLength * barWidth;
            currentBit = binary[i];
            currentRunLength = 1;
        }
    }
    // Final run
    if (currentBit === "1") {
        bars += `<rect x="${x.toFixed(4)}" y="0" width="${(currentRunLength * barWidth).toFixed(4)}" height="${height}" fill="black"/>`;
    }

    // Human-readable text
    let textElement = "";
    if (showText) {
        // First digit (outside the bars on the left)
        const firstDigitX = 0.5;
        // Middle digits (7 digits from position 6 to 12)
        const middleX = width / 2;
        // Last 6 digits on the right
        const lastStart = 7;

        textElement = `
      <text x="${firstDigitX}" y="${height + 2.5}" font-family="monospace" font-size="2.2" text-anchor="start" fill="black">${code[0]}</text>
      <text x="${middleX}" y="${height + 2.5}" font-family="monospace" font-size="2.2" text-anchor="middle" fill="black">${code.slice(1, 7)}</text>
      <text x="${width - 0.5}" y="${height + 2.5}" font-family="monospace" font-size="2.2" text-anchor="end" fill="black">${code.slice(7)}</text>
    `;
    }

    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${totalHeight}" width="${width}mm" height="${totalHeight}mm">
    <rect x="0" y="0" width="${width}" height="${totalHeight}" fill="white"/>
    ${bars}
    ${textElement}
  </svg>`;
}