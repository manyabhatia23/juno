import type {
  InputHTMLAttributes,
  SelectHTMLAttributes,
  TextareaHTMLAttributes,
} from 'react';
import { ChevronDown } from 'lucide-react';
import { cn } from '../../lib/cn';

// Shared text-control treatment: the shadow-button inset ring at rest and the
// ash glow ring on focus. An ash-mist border disappears on a white card; this
// ring is the one visible boundary for every text control (chat input, launch
// form, selects).
const CONTROL =
  'w-full bg-paper-white text-[14px] tracking-[-0.28px] text-ink-black shadow-button outline-none placeholder:text-smoke focus:shadow-glow disabled:opacity-60';

export function TextInput({ className, ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input className={cn(CONTROL, 'rounded-[50px] px-5 py-3 leading-none', className)} {...props} />
  );
}

export function TextArea({ className, ...props }: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      className={cn(CONTROL, 'resize-none rounded-[14px] px-5 py-3 leading-[1.5]', className)}
      {...props}
    />
  );
}

export function SelectInput({
  className,
  children,
  ...props
}: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <div className={cn('relative', className)}>
      <select
        className={cn(CONTROL, 'appearance-none rounded-[50px] px-5 py-3 pr-10 capitalize')}
        {...props}
      >
        {children}
      </select>
      <ChevronDown
        size={16}
        className="pointer-events-none absolute right-4 top-1/2 -translate-y-1/2 text-smoke"
      />
    </div>
  );
}
