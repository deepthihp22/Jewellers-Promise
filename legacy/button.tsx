import * as React from 'react';
import { Slot } from '@radix-ui/react-slot';
import { cva, type VariantProps } from 'class-variance-authority';
import { cn } from '@/lib/utils';
const buttonVariants=cva('inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-xl text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#b88a45] disabled:pointer-events-none disabled:opacity-50',{
 variants:{variant:{default:'bg-[#282722] text-white hover:bg-[#4b473c]',secondary:'border border-[#e9e6df] bg-[#f3f1ec] text-[#48463f] hover:bg-[#ebe8e0]',outline:'border border-[#e9e6df] bg-white text-[#48463f] hover:bg-[#f7f6f2]',ghost:'text-[#77746d] hover:bg-[#f1efe9]'},size:{default:'h-10 px-4 py-2',sm:'h-8 rounded-lg px-3',lg:'h-11 rounded-xl px-6',icon:'h-9 w-9'}},defaultVariants:{variant:'default',size:'default'}});
export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement>,VariantProps<typeof buttonVariants>{asChild?:boolean}
const Button=React.forwardRef<HTMLButtonElement,ButtonProps>(({className,variant,size,asChild=false,...props},ref)=>{const Comp=asChild?Slot:'button';return <Comp className={cn(buttonVariants({variant,size,className}))} ref={ref} {...props}/>;});
Button.displayName='Button';
export {Button,buttonVariants};
