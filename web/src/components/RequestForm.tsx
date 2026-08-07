import { useState } from "react";
import type { AdviceRequest } from "../types";

const DEFAULT_REQUEST: AdviceRequest = {
  request_id: "",
  query: "Client wants short-term leveraged exposure ahead of an earnings season.",
  product_type: "leveraged-etf",
  notional: 22000,
  jurisdiction: "us-sec",
  client: {
    client_id: "c-demo-01",
    tier: "retail",
    jurisdiction: "us-sec",
    risk_tolerance_assessed_on: "2026-06-15",
    investment_horizon_years: 2,
    liquid_net_worth: 150000,
    primary_language: "en",
    existing_annuity: false,
  },
};

export function RequestForm({ onSubmit, submitting }: { onSubmit: (r: AdviceRequest) => void; submitting: boolean }) {
  const [form, setForm] = useState<AdviceRequest>(DEFAULT_REQUEST);

  function update<K extends keyof AdviceRequest>(key: K, value: AdviceRequest[K]) {
    setForm((f) => ({ ...f, [key]: value }));
  }

  function updateClient<K extends keyof AdviceRequest["client"]>(key: K, value: AdviceRequest["client"][K]) {
    setForm((f) => ({ ...f, client: { ...f.client, [key]: value } }));
  }

  function submit(e: React.FormEvent) {
    e.preventDefault();
    const requestId = `req-${Date.now()}`;
    onSubmit({
      ...form,
      request_id: requestId,
      client: { ...form.client, jurisdiction: form.jurisdiction },
    });
  }

  return (
    <form onSubmit={submit} className="max-w-xl mx-auto py-16">
      <h1 className="font-display text-3xl mb-1">Adjudicator</h1>
      <p className="font-body text-sm text-annotation mb-8">
        No adjudications yet. Submit a recommendation to open a docket.
      </p>

      <label className="block font-data text-xs uppercase tracking-widest text-annotation mb-1">Query</label>
      <textarea
        className="w-full border border-rule bg-record px-3 py-2 mb-4 font-body text-sm"
        rows={3}
        value={form.query}
        onChange={(e) => update("query", e.target.value)}
      />

      <div className="grid grid-cols-2 gap-4 mb-4">
        <div>
          <label className="block font-data text-xs uppercase tracking-widest text-annotation mb-1">
            Product type
          </label>
          <input
            className="w-full border border-rule bg-record px-3 py-2 font-data text-sm"
            value={form.product_type}
            onChange={(e) => update("product_type", e.target.value)}
          />
        </div>
        <div>
          <label className="block font-data text-xs uppercase tracking-widest text-annotation mb-1">
            Notional (USD)
          </label>
          <input
            type="number"
            className="w-full border border-rule bg-record px-3 py-2 font-data text-sm"
            value={form.notional}
            onChange={(e) => update("notional", Number(e.target.value))}
          />
        </div>
        <div>
          <label className="block font-data text-xs uppercase tracking-widest text-annotation mb-1">
            Jurisdiction
          </label>
          <select
            className="w-full border border-rule bg-record px-3 py-2 font-data text-sm"
            value={form.jurisdiction}
            onChange={(e) => update("jurisdiction", e.target.value)}
          >
            <option value="us-sec">us-sec</option>
            <option value="eu-mifid">eu-mifid</option>
            <option value="medicare">medicare</option>
          </select>
        </div>
        <div>
          <label className="block font-data text-xs uppercase tracking-widest text-annotation mb-1">
            Client tier
          </label>
          <select
            className="w-full border border-rule bg-record px-3 py-2 font-data text-sm"
            value={form.client.tier}
            onChange={(e) => updateClient("tier", e.target.value as AdviceRequest["client"]["tier"])}
          >
            <option value="retail">retail</option>
            <option value="professional">professional</option>
            <option value="institutional">institutional</option>
          </select>
        </div>
        <div>
          <label className="block font-data text-xs uppercase tracking-widest text-annotation mb-1">
            Risk assessed on
          </label>
          <input
            type="date"
            className="w-full border border-rule bg-record px-3 py-2 font-data text-sm"
            value={form.client.risk_tolerance_assessed_on ?? ""}
            onChange={(e) => updateClient("risk_tolerance_assessed_on", e.target.value || null)}
          />
        </div>
        <div>
          <label className="block font-data text-xs uppercase tracking-widest text-annotation mb-1">
            Horizon (years)
          </label>
          <input
            type="number"
            step="0.5"
            className="w-full border border-rule bg-record px-3 py-2 font-data text-sm"
            value={form.client.investment_horizon_years ?? ""}
            onChange={(e) => updateClient("investment_horizon_years", Number(e.target.value))}
          />
        </div>
        <div>
          <label className="block font-data text-xs uppercase tracking-widest text-annotation mb-1">
            Liquid net worth
          </label>
          <input
            type="number"
            className="w-full border border-rule bg-record px-3 py-2 font-data text-sm"
            value={form.client.liquid_net_worth ?? ""}
            onChange={(e) => updateClient("liquid_net_worth", Number(e.target.value))}
          />
        </div>
        <div className="flex items-end gap-2">
          <input
            id="existing-annuity"
            type="checkbox"
            checked={form.client.existing_annuity}
            onChange={(e) => updateClient("existing_annuity", e.target.checked)}
          />
          <label htmlFor="existing-annuity" className="font-data text-xs uppercase tracking-widest text-annotation">
            Existing annuity
          </label>
        </div>
      </div>

      <button
        type="submit"
        disabled={submitting}
        className="font-data text-xs uppercase tracking-widest px-4 py-2 border border-ink bg-ink text-record hover:bg-ink/90 disabled:opacity-50"
      >
        {submitting ? "Opening docket…" : "Submit recommendation"}
      </button>
    </form>
  );
}
