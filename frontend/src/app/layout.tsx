import type { Metadata, Viewport } from 'next';
import './globals.css';
import AppShell from '@/components/shell/AppShell';

export const metadata: Metadata = {
  title: { default: 'Opcodile, a MIPS32 simulator', template: '%s · Opcodile' },
  description: 'Write, run and look inside MIPS32 programs: the datapath, pipeline, memory and caches, step by step.',
};

export const viewport: Viewport = {
  themeColor: [
    { media: '(prefers-color-scheme: light)', color: '#F6F7F5' },
    { media: '(prefers-color-scheme: dark)', color: '#14171C' },
  ],
};

const themeScript = `try{var q=new URLSearchParams(location.search).get('theme');var t=q||localStorage.getItem('mips-studio.theme');if(t!=='light'&&t!=='dark'){t='light'}document.documentElement.dataset.theme=t}catch(e){document.documentElement.dataset.theme='light'}`;

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body>
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
