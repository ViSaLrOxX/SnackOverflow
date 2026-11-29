// Brand mark: a pine tree with the lantern-yellow moon beside it.
export const BrandMark = ({ size = 26 }: { size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden className="brand-mark">
    <path d="M15 3l-6.5 8.5h3.2L6 19h3.8L5 26.5h20L20.2 19H24l-5.7-7.5h3.2z" fill="currentColor" />
    <rect x="13.6" y="26" width="2.8" height="4" fill="currentColor" />
    <circle cx="26" cy="7" r="2.6" fill="var(--lantern)" />
  </svg>
);

// Retained for callers that still render it; the redesign has no hero art.
export const HeroArt = (_props: { size?: number }) => null;

// Chain start: the trailhead marker where the lecturer's account begins.
export const BookIcon = ({ size = 16 }: { size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 16 16" aria-hidden>
    <path d="M4 15V2M4 2.5h8.5L11 5.5l1.5 3H4" fill="none" stroke="currentColor" strokeWidth="1.4"
      strokeLinejoin="round" strokeLinecap="round" />
  </svg>
);

// Chain end: the tent at camp.
export const CapIcon = ({ size = 15 }: { size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 16 16" aria-hidden>
    <path d="M1.5 13.5L8 2.5l6.5 11zM8 2.5v11M6 13.5L8 9.5l2 4" fill="none" stroke="currentColor" strokeWidth="1.3"
      strokeLinejoin="round" strokeLinecap="round" />
  </svg>
);
