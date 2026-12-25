import type { Metadata } from "next";
import { ExecutionPage } from "./execution";

export const metadata: Metadata = { title: "Execution" };

export default async function Page(props: { params: Promise<{ id: string }> }) {
  const { id } = await props.params;
  return <ExecutionPage id={encodeURIComponent(id)} />;
}
