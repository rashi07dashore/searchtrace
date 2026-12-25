import type { Metadata } from "next";
import { InvestigationsPage } from "./investigations";

export const metadata: Metadata = { title: "Investigations" };

export default function Page() {
  return <InvestigationsPage />;
}
