import { cn } from '../../lib/cn';

interface SkeletonProps {
  className?: string;
  /** Border radius in px so the skeleton matches the component it stands in for. */
  radius?: number;
}

// Pulsing ash-mist placeholder. Radius should match the real component.
export function Skeleton({ className, radius = 16 }: SkeletonProps) {
  return (
    <div
      className={cn('animate-pulse bg-ash-mist', className)}
      style={{ borderRadius: `${radius}px` }}
    />
  );
}
