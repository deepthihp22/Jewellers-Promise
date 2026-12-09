import type { Metadata } from 'next';
import './globals.css';
import Providers from '@/components/Providers';
export const metadata: Metadata = { title: 'Jewellers Promise — Every gram, verifiable', description: 'A transparent operating system for gold exchange, inventory and karigar job-work.' };
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) { return <html lang="en"><body><Providers>{children}</Providers></body></html>; }
