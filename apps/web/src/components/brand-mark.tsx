/** The D in a serif, over a highlighter stroke: a passage marked in its source. */
export const D_PATH =
  "M7 6H15.6C21.6 6 25.6 10.2 25.6 16C25.6 21.8 21.6 26 15.6 26H7V25L9.3 24.5V7.5L7 7Z M12.7 7.6V24.4H15.3C19.7 24.4 22 21 22 16C22 11 19.7 7.6 15.3 7.6Z";

export function BrandMark({ size = 24 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" className="shrink-0">
      <rect x="4.5" y="18" width="23" height="6.2" rx="1" fill="var(--logo-mark)" />
      <rect x="4.5" y="23.2" width="23" height="1.1" fill="var(--mark-edge)" />
      <path fillRule="evenodd" d={D_PATH} fill="var(--brand)" />
    </svg>
  );
}
