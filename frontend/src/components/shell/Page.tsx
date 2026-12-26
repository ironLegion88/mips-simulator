/**
 * What a route shows, under the shell's header. This is the element that scrolls, so it also takes the focus, on a
 * click in its text or from the skip link: Page Down, Space and the arrow keys scroll what has the focus.
 */
export default function Page({ className = '', children }: { className?: string; children: React.ReactNode }) {
  return <div id="content" tabIndex={-1} className={`h-full overflow-auto outline-none ${className}`}>{children}</div>;
}
