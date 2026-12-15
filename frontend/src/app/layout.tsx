import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Agentic E-Commerce Admin & Inventory",
  description: "Internal operations, inventory management, and AI agent console",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-background font-sans antialiased">
        {children}
      </body>
    </html>
  );
}
