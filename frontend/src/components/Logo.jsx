export default function Logo({ size = 34 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 40 40" aria-hidden="true" className="shrink-0">
      <defs>
        <linearGradient id="gyLogoGrad" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#0f2f21" />
          <stop offset="100%" stopColor="#166534" />
        </linearGradient>
      </defs>
      <rect width="40" height="40" rx="11" fill="url(#gyLogoGrad)" />
      <circle cx="20" cy="20" r="13.5" stroke="#4ade80" strokeOpacity="0.25" strokeWidth="1.2" fill="none" />
      <path d="M12 28c0-9 6-15 16-16 0 10-6 16-16 16z" fill="#4ade80" />
      <path d="M12 28c4-5 8-8 13-11" stroke="#0f2f21" strokeWidth="1.8" fill="none" strokeLinecap="round" />
    </svg>
  );
}
