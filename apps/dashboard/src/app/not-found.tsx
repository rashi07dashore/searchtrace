import Link from "next/link";
import { Empty } from "@/components/common";

export default function NotFound() {
  return (
    <Empty title="This page does not exist">
      <Link href="/" className="text-brand hover:underline">
        Go to the overview
      </Link>
    </Empty>
  );
}
