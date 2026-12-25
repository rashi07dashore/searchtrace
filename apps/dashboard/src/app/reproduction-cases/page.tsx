import type { Metadata } from "next";
import { CasesPage } from "./cases";

export const metadata: Metadata = { title: "Reproduction cases" };

export default function Page() {
  return <CasesPage />;
}
