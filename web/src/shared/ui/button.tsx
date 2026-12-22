// Adapted from shadcn/ui, base-nova. See THIRD_PARTY.md.
import { Button as ButtonPrimitive } from "@base-ui/react/button";
import { cva, type VariantProps } from "class-variance-authority";
import { twMerge } from "tailwind-merge";

const buttonVariants = cva(
  "action inline-flex items-center justify-center gap-2 disabled:cursor-wait disabled:opacity-70",
  {
    variants: { variant: { default: "primary", secondary: "secondary" } },
    defaultVariants: { variant: "default" },
  },
);

export function Button({
  className,
  variant = "default",
  ...props
}: Omit<ButtonPrimitive.Props, "className"> &
  VariantProps<typeof buttonVariants> & { className?: string }) {
  return (
    <ButtonPrimitive
      data-slot="button"
      className={twMerge(buttonVariants({ variant }), className)}
      {...props}
    />
  );
}
