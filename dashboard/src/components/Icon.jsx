/** Small line icons, drawn on a 20×20 grid at 1.5px strokes. Decorative unless labelled. */
const PATHS = {
  overview: "M3 16.5h14M5.5 13V9M10 13V5M14.5 13v-6",
  monitor: "M2.5 7.5h15v5h-15zM8 7.5v5M12 7.5v5M10 10h.01",
  setups: "M3 9.5h14M5 9.5v7M15 9.5v7M7 9.5V5.5h6v4",
  compare: "M4 16.5V8M8 16.5V4M12 16.5v-6M16 16.5V7",
  assistant: "M4 4.5h12v8H9l-3.5 3v-3H4z",
  settings: "M10 7a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM10 2.5v2M10 15.5v2M2.5 10h2M15.5 10h2M4.7 4.7l1.4 1.4M13.9 13.9l1.4 1.4M4.7 15.3l1.4-1.4M13.9 6.1l1.4-1.4",
  signout: "M8 4H4.5v12H8M12 6.5L15.5 10 12 13.5M15.5 10H8",
  plus: "M10 4v12M4 10h12",
  refresh: "M15.5 8A6 6 0 1 0 16 11.5M15.5 3.5V8H11",
  popout: "M11 3.5h5.5V9M16.5 3.5L10 10M8 4.5H3.5v12h12V12",
  trash: "M4.5 6h11M8 6V4h4v2M6 6l.7 10h6.6L14 6",
  bell: "M6 13.5V9a4 4 0 0 1 8 0v4.5l1.5 1.5h-11zM8.5 17h3",
  send: "M3.5 10l13-6-5 13-2-5z",
  arrowLeft: "M16 10H4M8.5 5.5L4 10l4.5 4.5",
  check: "M4.5 10.5l3.5 3.5 7.5-8",
  alert: "M10 3l7.5 13.5h-15zM10 8.5v3.5M10 14h.01",
};

export function Icon({ name, size = 20, label }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      focusable="false"
    >
      <path d={PATHS[name]} />
    </svg>
  );
}
