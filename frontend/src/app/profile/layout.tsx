import type { Metadata } from 'next';

// The page is a client component, which cannot name itself
export const metadata: Metadata = { title: 'Run profile' };

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
