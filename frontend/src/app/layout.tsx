import type { Metadata } from "next";
import "./globals.css";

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
    <html lang="en">
      <body className="antialiased min-h-screen bg-slate-50 text-slate-900">
        {children}
      </body>
    </html>
  );
}
