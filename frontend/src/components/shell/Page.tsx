/**
 * What a route shows, under the shell's header. This is the element that scrolls, so it also takes the focus, on a
 * click in its text or from the skip link: Page Down, Space and the arrow keys scroll what has the focus.
 * In a short window it is as high as its content, and the shell scrolls it together with the header.
 * It is positioned, as is each scrolling area in it, so that text for screen readers scrolls and ends with it.
 */
export default function Page({ className = '', children }: { className?: string; children: React.ReactNode }) {
  return <div id="content" tabIndex={-1} className={`relative h-full overflow-auto short:overflow-visible outline-none ${className}`}>{children}</div>;
}
