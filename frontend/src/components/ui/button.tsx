import * as React from 'react';
import { Slot } from '@radix-ui/react-slot';
import { cva, type VariantProps } from 'class-variance-authority';
import { cn } from '@/lib/utils';

const buttonVariants = cva(
  'inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-[8px] text-[12px] font-medium transition-all focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-[#d4af37] disabled:pointer-events-none disabled:opacity-45',
  {
    variants: {
      variant: {
        default:
          'bg-gradient-to-br from-[#ebd07c] to-[#c99d32] text-[#0e0e11] border border-[#f5e098]/70 font-semibold hover:brightness-105',
        secondary:
          'bg-white/[0.04] text-[#f5f3ee] border border-white/[0.12] hover:bg-white/[0.08] hover:border-[#d4af37]/45',
        outline:
          'bg-transparent text-[#d8d4cc] border border-white/[0.12] hover:bg-white/[0.05] hover:border-[#d4af37]/45',
        ghost: 'text-[#9e9990] hover:bg-white/[0.05] hover:text-[#f5f3ee]',
        oxblood:
          'bg-[#7a1e34] text-[#fff5f6] border border-[#e08094]/30 hover:bg-[#8c233a]',
      },
      size: {
        default: 'h-9 px-4 py-2',
        sm: 'h-8 px-3 text-[11px]',
        lg: 'h-10 px-6',
        icon: 'h-8 w-8',
      },
    },
    defaultVariants: {
      variant: 'default',
      size: 'default',
    },
  }
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  asChild?: boolean;
}

const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild = false, ...props }, ref) => {
    const Comp = asChild ? Slot : 'button';
    return <Comp className={cn(buttonVariants({ variant, size, className }))} ref={ref} {...props} />;
  }
);
Button.displayName = 'Button';

export { Button, buttonVariants };
