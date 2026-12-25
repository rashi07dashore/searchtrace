import type { Metadata } from "next";
import { CasePage } from "./case";

export const metadata: Metadata = { title: "Reproduction case" };

export default async function Page(props: { params: Promise<{ id: string }> }) {
  const { id } = await props.params;
  return <CasePage id={encodeURIComponent(id)} />;
}
