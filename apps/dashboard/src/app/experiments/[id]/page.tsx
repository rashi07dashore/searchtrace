import type { Metadata } from "next";
import { ExperimentPage } from "./experiment";

export const metadata: Metadata = { title: "Experiment" };

export default async function Page(props: { params: Promise<{ id: string }> }) {
  const { id } = await props.params;
  return <ExperimentPage id={encodeURIComponent(id)} />;
}
