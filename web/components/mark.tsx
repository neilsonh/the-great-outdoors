import { markSvg } from "@/lib/marks";

export function Mark({ name, className }: { name: string; className?: string }) {
  return <svg viewBox="0 0 24 24" aria-hidden className={className} dangerouslySetInnerHTML={{ __html: markSvg(name) }} />;
}
