import { Skeleton } from "@/components/states";

export default function Loading() {
  return (
    <div className="stack" aria-busy="true" aria-live="polite">
      <Skeleton h={40} w="40%" />
      <Skeleton h={18} w="60%" />
      <div className="grid grid-2">
        <Skeleton h={180} />
        <Skeleton h={180} />
      </div>
    </div>
  );
}
