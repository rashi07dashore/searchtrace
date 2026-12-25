import type { Metadata } from "next";
import { SessionPage } from "./session";

export const metadata: Metadata = { title: "Session" };

export default async function Page(props: { params: Promise<{ id: string }> }) {
  const { id } = await props.params;
  return <SessionPage id={encodeURIComponent(id)} />;
}
