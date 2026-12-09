import { BrandMark } from "@/components/brand-mark";

export function Wordmark() {
  return (
    <span className="flex items-center gap-1.5 px-2">
      <BrandMark size={26} />
      <span className="font-serif text-wordmark font-medium">Docent</span>
    </span>
  );
}
