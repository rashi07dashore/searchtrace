import type { Metadata } from "next";
import { NewExperimentPage } from "./new-experiment";

export const metadata: Metadata = { title: "New experiment" };

export default async function Page(props: {
  searchParams: Promise<{ execution?: string | string[] }>;
}) {
  const { execution } = await props.searchParams;
  return <NewExperimentPage execution={typeof execution === "string" ? execution : ""} />;
}
