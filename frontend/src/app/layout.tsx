import type { Metadata } from 'next';
import './globals.css';
import Providers from '@/components/Providers';
import MysuruShell from '@/components/MysuruShell';

export const metadata: Metadata = {
  title: 'Jewellers Promise — TolaTwin 3D Atelier',
  description:
    'Minimal 3D luxury jewellery operating system for transparent gold exchange, karigar custody, Digital Twins, and verifiable records.',
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>
        <Providers>
          <MysuruShell>{children}</MysuruShell>
        </Providers>
      </body>
    </html>
  );
}
