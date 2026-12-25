import type { Metadata } from "next";
import { ComparePage } from "./compare";

export const metadata: Metadata = { title: "Compare" };

export default async function Page(props: {
  searchParams: Promise<{ baseline?: string; other?: string }>;
}) {
  const { baseline = "", other = "" } = await props.searchParams;
  return <ComparePage baseline={baseline} other={other} />;
}
