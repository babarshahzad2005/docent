import { ImageResponse } from "next/og";

import { D_PATH } from "@/components/brand-mark";

export const size = { width: 180, height: 180 };
export const contentType = "image/png";

/** The home-screen icon: the mark on a full green square (iOS rounds the corners). */
export default function AppleIcon() {
  return new ImageResponse(
    <div
      style={{
        width: 180,
        height: 180,
        display: "flex",
        background: "#2f5d50",
      }}
    >
      <svg width="180" height="180" viewBox="0 0 32 32">
        <rect x="4.5" y="18" width="23" height="6.2" rx="1" fill="#c99a2e" />
        <rect x="4.5" y="23.2" width="23" height="1.1" fill="#f6e3ae" />
        <path fillRule="evenodd" d={D_PATH} fill="#f3f2ee" />
      </svg>
    </div>,
    size,
  );
}
