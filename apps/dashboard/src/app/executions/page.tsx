import type { Metadata } from "next";
import { ExecutionsPage } from "./executions";

export const metadata: Metadata = { title: "Executions" };

export default async function Page(props: { searchParams: Promise<{ status?: string }> }) {
  const { status = "" } = await props.searchParams;
  return <ExecutionsPage key={status} initialStatus={status} />;
}
