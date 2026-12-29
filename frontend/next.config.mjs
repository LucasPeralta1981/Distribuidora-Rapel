/** @type {import('next').NextConfig} */
const nextConfig = {
  // Servidor autocontenido (.next/standalone) para la imagen Docker de Cloud Run.
  output: "standalone",
  turbopack: {
    root: process.cwd(),
  },
  images: {
    unoptimized: true,
  },
};

export default nextConfig;
