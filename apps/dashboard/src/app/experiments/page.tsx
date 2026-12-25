import type { Metadata } from "next";
import { ExperimentsPage } from "./experiments";

export const metadata: Metadata = { title: "Experiments" };

export default function Page() {
  return <ExperimentsPage />;
}
