import { cn } from '../../lib/cn';
import { PillButton } from './PillButton';

interface ErrorStateProps {
  message: string;
  onRetry?: () => void;
  className?: string;
}

/**
 * The single error treatment: a plain-spoken sentence and a ghost retry pill.
 * One voice everywhere ("... could not be loaded. Check that the Agora backend
 * is running, then try again."); whimsy would undercut the honesty brand.
 */
export function ErrorState({ message, onRetry, className }: ErrorStateProps) {
  return (
    <div className={cn('flex flex-col items-start gap-4 py-4', className)}>
      <p className="max-w-[520px] text-[16px] leading-[1.5] tracking-[-0.32px] text-graphite">
        {message}
      </p>
      {onRetry ? (
        <PillButton variant="ghost" onClick={onRetry}>
          Try again
        </PillButton>
      ) : null}
    </div>
  );
}
