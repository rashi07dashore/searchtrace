import type { Metadata } from "next";
import { InvestigationPage } from "./investigation";

export const metadata: Metadata = { title: "Investigation" };

export default async function Page(props: { params: Promise<{ id: string }> }) {
  const { id } = await props.params;
  return <InvestigationPage id={encodeURIComponent(id)} />;
}
