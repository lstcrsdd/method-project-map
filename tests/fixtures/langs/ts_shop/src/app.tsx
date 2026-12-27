import React from "react";
import * as billing from "./core";
import { InvoiceService, Repo } from "./billing/invoice";

const repo: Repo = { save: () => undefined };

export function App() {
  const service = new InvoiceService(repo);
  return <Summary service={service} />;
}

function Summary(props: { service: InvoiceService }) {
  return <div>{String(props.service)}</div>;
}

queueMicrotask(() => {
  const credit = new billing.Money(1);
  credit.add(credit);
});
