import * as React from 'react';
import { Slot } from '@radix-ui/react-slot';
import { cva, type VariantProps } from 'class-variance-authority';
import { cn } from '@/lib/utils';

const buttonVariants = cva(
  'inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-[4px] text-[12px] font-medium tracking-[0.02em] transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-[#9a7b3e] disabled:pointer-events-none disabled:opacity-45',
  {
    variants: {
      variant: {
        default: 'bg-[#1c1a17] text-[#fbf9f4] border border-[#1c1a17] hover:bg-[#35312b]',
        secondary: 'bg-transparent text-[#1c1a17] border border-[#c9bea8] hover:bg-[#efe9dc] hover:border-[#9a7b3e]',
        outline: 'bg-[#fdfcf8] text-[#1c1a17] border border-[#d5cbb8] hover:bg-[#f6f2e9]',
        ghost: 'text-[#5b554c] hover:bg-[#efe9dc] hover:text-[#1c1a17]',
        oxblood: 'bg-[#6b2737] text-[#fbf9f4] border border-[#6b2737] hover:bg-[#541d2a]',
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
