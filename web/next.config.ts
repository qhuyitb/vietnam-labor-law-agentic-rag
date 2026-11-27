import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  // Image Docker chỉ chép `.next/standalone`, không cần cài lại node_modules
  output: "standalone",
  // Chỉ có tác dụng với `next dev`: cho mở trang bằng 127.0.0.1 (README và .env.example ghi địa chỉ
  // này), không thì Next chặn kết nối hot-reload từ origin khác `localhost`
  allowedDevOrigins: ["127.0.0.1"],
  // Hai root layout ((public), (admin)) nên 404 của URL không khớp do app/global-not-found.tsx dựng
  experimental: { globalNotFound: true },
};

export default nextConfig;
