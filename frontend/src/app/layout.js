import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata = {
  title: {
    default: "RAPEL | Repuestos y productos para tu vehículo",
    template: "%s | RAPEL",
  },
  description:
    "Encontrá herramientas, lubricantes, neumáticos y repuestos en la tienda online de RAPEL, en Tandil.",
  applicationName: "RAPEL",
};

export default function RootLayout({ children }) {
  return (
    <html
      lang="es-AR"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="flex min-h-full flex-col bg-gray-50 text-gray-900">
        {children}
      </body>
    </html>
  );
}
