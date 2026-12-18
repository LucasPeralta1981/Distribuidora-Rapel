import "./globals.css";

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
      className="h-full antialiased"
    >
      <body className="flex min-h-full flex-col bg-[#eef3f8] text-gray-900">
        {children}
      </body>
    </html>
  );
}
