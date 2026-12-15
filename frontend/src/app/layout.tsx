import type { Metadata } from "next";
import { JetBrains_Mono, Plus_Jakarta_Sans } from "next/font/google";
import "./globals.css";

const jakarta = Plus_Jakarta_Sans({
  subsets: ["latin"],
  variable: "--font-sans",
  display: "swap",
});

const mono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Eye7 CarePilot — Clinical WhatsApp Triage & Insurance Co-Pilot",
  description:
    "Ophthalmology WhatsApp Triage, Multi-Branch Appointment, Health Insurance/Reimbursement Co-Pilot, and Patient Lifecycle Platform for Eye7 Eye Hospitals (Delhi-NCR).",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${jakarta.variable} ${mono.variable}`}>
      <body className="antialiased min-h-screen bg-slate-100 text-slate-900 font-sans">
        {children}
      </body>
    </html>
  );
}
