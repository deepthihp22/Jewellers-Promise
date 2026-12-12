import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatINR(amount: number, decimals = 0): string {
  if (!Number.isFinite(amount)) return '₹0';
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(amount);
}

export function formatGrams(weight: number, decimals = 3): string {
  if (!Number.isFinite(weight)) return '0.000 g';
  return `${weight.toFixed(decimals)} g`;
}

export function validateHuidFormat(raw: string): {
  valid: boolean;
  normalized: string | null;
  status: 'NOT_PROVIDED' | 'FORMAT_VALID' | 'VERIFICATION_FAILED';
} {
  const cleaned = raw.trim().toUpperCase();
  if (!cleaned) return { valid: false, normalized: null, status: 'NOT_PROVIDED' };
  if (/^[A-Z0-9]{6}$/.test(cleaned)) {
    return { valid: true, normalized: cleaned, status: 'FORMAT_VALID' };
  }
  return { valid: false, normalized: null, status: 'VERIFICATION_FAILED' };
}
