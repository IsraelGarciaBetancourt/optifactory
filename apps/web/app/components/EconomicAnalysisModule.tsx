"use client";

import { authenticatedFetch } from "../lib/api";

import { useCallback, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import {
  AlertTriangle, BadgeDollarSign, Boxes, CircleDollarSign, Database,
  Factory, RefreshCw, Scale, TrendingUp,
} from "lucide-react";
import {
  CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";

import type {
  EconomicAnalysisOverview,
  EconomicNumericValue,
} from "../lib/economic-analysis-types";

const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";
type EconomicTab = "margins" | "contracts" | "parameters";

function numeric(value: EconomicNumericValue | null | undefined) {
  const parsed = Number(value ?? 0);
  return Number.isFinite(parsed) ? parsed : 0;
}

function usd(value: EconomicNumericValue | null | undefined, digits = 2) {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(numeric(value));
}

function number(value: EconomicNumericValue | null | undefined, digits = 2) {
  return numeric(value).toLocaleString("es-PE", { maximumFractionDigits: digits });
}

function percent(value: EconomicNumericValue | null | undefined) {
  return `${number(numeric(value) * 100, 2)}%`;
}

function marginPercent(value: EconomicNumericValue | null | undefined) {
  return `${number(value, 2)}%`;
}

function formatDate(value: string) {
  return new Date(value).toLocaleString("es-PE", { dateStyle: "medium", timeStyle: "short" });
}

export function EconomicAnalysisModule() {
  const [data, setData] = useState<EconomicAnalysisOverview | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<EconomicTab>("margins");
  const [product, setProduct] = useState("");
  const [market, setMarket] = useState("");
  const [scenario, setScenario] = useState(1);
  const [contractCustomer, setContractCustomer] = useState("");
  const [contractProduct, setContractProduct] = useState("");
  const [contractTermKey, setContractTermKey] = useState("");

  const loadEconomicData = useCallback(async () => {
    setIsLoading(true);
    try {
      const response = await authenticatedFetch(`${apiBaseUrl}/economic-analysis/overview`, { cache: "no-store" });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail ?? "No se pudo consultar el análisis económico.");
      const overview = payload as EconomicAnalysisOverview;
      const firstNonContract = overview.non_contract_economics[0];
      const firstContract = overview.contract_economics[0];
      const firstTerm = overview.contract_terms[0];
      setData(overview);
      setProduct((current) => overview.non_contract_economics.some((item) => item.product_code === current) ? current : firstNonContract?.product_code ?? "");
      setMarket((current) => overview.non_contract_economics.some((item) => item.market_code === current) ? current : firstNonContract?.market_code ?? "");
      setScenario((current) => overview.scenarios.includes(current) ? current : overview.scenarios[0] ?? 1);
      setContractCustomer((current) => overview.contract_economics.some((item) => item.customer_code === current) ? current : firstContract?.customer_code ?? "");
      setContractProduct((current) => overview.contract_economics.some((item) => item.product_code === current) ? current : firstContract?.product_code ?? "");
      setContractTermKey((current) => overview.contract_terms.some((item) => termKey(item) === current) ? current : firstTerm ? termKey(firstTerm) : "");
      setError(null);
    } catch (loadError) {
      setData(null);
      setError(loadError instanceof Error ? loadError.message : "No se pudo consultar el análisis económico.");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => { loadEconomicData(); }, [loadEconomicData]);

  const products = useMemo(() => data ? Array.from(new Set(data.non_contract_economics.map((item) => item.product_code))) : [], [data]);
  const markets = useMemo(() => data ? Array.from(new Set(data.non_contract_economics.filter((item) => item.product_code === product).map((item) => item.market_code))) : [], [data, product]);
  const contractCustomers = useMemo(() => data ? Array.from(new Set(data.contract_economics.map((item) => item.customer_code))) : [], [data]);
  const contractProducts = useMemo(() => data ? Array.from(new Set(data.contract_economics.filter((item) => item.customer_code === contractCustomer).map((item) => item.product_code))) : [], [contractCustomer, data]);
  const customerTerms = useMemo(() => data?.contract_terms.filter((item) => item.customer_code === contractCustomer) ?? [], [contractCustomer, data]);

  useEffect(() => {
    if (markets.length && !markets.includes(market)) setMarket(markets[0]);
  }, [market, markets]);
  useEffect(() => {
    if (contractProducts.length && !contractProducts.includes(contractProduct)) setContractProduct(contractProducts[0]);
  }, [contractProduct, contractProducts]);
  useEffect(() => {
    if (customerTerms.length && !customerTerms.some((item) => termKey(item) === contractTermKey)) setContractTermKey(termKey(customerTerms[0]));
  }, [contractTermKey, customerTerms]);

  const nonContractRows = useMemo(() => {
    if (!data) return [];
    const economics = new Map(data.non_contract_economics
      .filter((item) => item.product_code === product && item.market_code === market)
      .map((item) => [item.period, item]));
    const demands = new Map(data.non_contract_demands
      .filter((item) => item.product_code === product && item.market_code === market && item.scenario === scenario)
      .map((item) => [item.period, numeric(item.demand)]));
    return data.periods.map((period) => {
      const item = economics.get(period);
      const directMargin = numeric(item?.direct_unit_margin);
      return {
        period,
        price: numeric(item?.sales_price),
        cost: numeric(item?.product_cost),
        margin: directMargin,
        marginPct: numeric(item?.direct_margin_pct),
        demand: demands.get(period) ?? 0,
        isProfitable: directMargin > 0,
      };
    });
  }, [data, market, product, scenario]);

  const selectedTerm = customerTerms.find((item) => termKey(item) === contractTermKey) ?? customerTerms[0];
  const contractRows = useMemo(() => {
    if (!data) return [];
    const discount = numeric(selectedTerm?.discount);
    const economics = new Map(data.contract_economics
      .filter((item) => item.customer_code === contractCustomer && item.product_code === contractProduct)
      .map((item) => [item.period, item]));
    const demands = new Map(data.contract_demands
      .filter((item) => item.customer_code === contractCustomer && item.product_code === contractProduct && item.scenario === scenario)
      .map((item) => [item.period, numeric(item.demand)]));
    return data.periods.map((period) => {
      const item = economics.get(period);
      const basePrice = numeric(item?.base_sales_price);
      const effectivePrice = basePrice * (1 - discount);
      const productCost = numeric(item?.product_cost);
      const directMargin = effectivePrice - productCost;
      const demand = demands.get(period) ?? 0;
      return {
        period,
        basePrice,
        effectivePrice,
        cost: productCost,
        margin: directMargin,
        marginPct: effectivePrice ? directMargin / effectivePrice * 100 : 0,
        demand,
        revenue: effectivePrice * demand,
        directCost: productCost * demand,
        contribution: directMargin * demand,
        market: item?.market_code ?? "—",
      };
    });
  }, [contractCustomer, contractProduct, data, scenario, selectedTerm?.discount]);

  return <div className="module-view economic-module-view">
    <section className="module-hero">
      <div className="module-hero-copy"><p className="eyebrow">Módulo 04</p><div className="module-title-row"><span><CircleDollarSign size={23} /></span><h1>Costos y rentabilidad modelada</h1></div><p>Compara precios, costos de producto y márgenes directos para preparar la función económica del optimizador.</p></div>
      <span className="module-status available"><span className="connection-dot" />Operativo</span>
    </section>

    {data && <section className="active-source-strip"><Database size={17} /><div><small>Dataset activo</small><strong>{data.dataset.original_filename}</strong></div><span>{data.dataset.version}</span><span>Actualizado {formatDate(data.dataset.created_at)}</span><button type="button" onClick={loadEconomicData} disabled={isLoading} aria-label="Actualizar módulo"><RefreshCw size={16} className={isLoading ? "is-spinning" : ""} /></button></section>}

    {data && <section className="currency-assumption"><BadgeDollarSign size={19} /><div><strong>Moneda de trabajo: dólares estadounidenses (USD)</strong><p>{data.assumptions.currency_note} Los valores originales de PostgreSQL permanecen sin cambios.</p></div><span>Supuesto del proyecto</span></section>}

    <section className="resource-metric-grid" aria-label="Resumen económico">
      <EconomicMetric icon={<Boxes size={19} />} label="Costo promedio producto" value={data ? usd(data.summary.average_product_cost, 4) : undefined} detail={`${data?.summary.product_count ?? 0} productos`} loading={isLoading} />
      <EconomicMetric icon={<TrendingUp size={19} />} label="Precio no contractual" value={data ? usd(data.summary.average_non_contract_price, 4) : undefined} detail="Promedio descriptivo" loading={isLoading} />
      <EconomicMetric icon={<Scale size={19} />} label="Registros con margen +" value={data ? `${data.summary.profitable_non_contract_price_count}/${data.summary.non_contract_price_count}` : undefined} detail="Antes de otros costos" loading={isLoading} />
      <EconomicMetric icon={<Factory size={19} />} label="Parámetro de inventario" value={data ? usd(data.summary.holding_cost, 6) : undefined} detail="Base de aplicación pendiente" loading={isLoading} />
    </section>

    {error && <section className="resource-state error"><AlertTriangle size={24} /><div><strong>No se pudo abrir el módulo</strong><p>{error}</p></div><button type="button" onClick={loadEconomicData}>Reintentar</button></section>}
    {isLoading && !data && <section className="resource-state"><RefreshCw className="is-spinning" size={24} /><div><strong>Cargando costos y precios</strong><p>Consultando el dataset activo en PostgreSQL.</p></div></section>}

    {data && <>
      <section className="resource-tabs" aria-label="Secciones económicas">
        <button type="button" className={activeTab === "margins" ? "active" : ""} onClick={() => setActiveTab("margins")}><TrendingUp size={17} />Margen no contractual</button>
        <button type="button" className={activeTab === "contracts" ? "active" : ""} onClick={() => setActiveTab("contracts")}><CircleDollarSign size={17} />Economía contractual</button>
        <button type="button" className={activeTab === "parameters" ? "active" : ""} onClick={() => setActiveTab("parameters")}><Factory size={17} />Parámetros de costo</button>
      </section>

      {activeTab === "margins" && <NonContractMarginView data={data} products={products} markets={markets} product={product} market={market} scenario={scenario} rows={nonContractRows} onProduct={setProduct} onMarket={setMarket} onScenario={setScenario} />}
      {activeTab === "contracts" && <ContractEconomicsView data={data} customers={contractCustomers} products={contractProducts} terms={customerTerms} customer={contractCustomer} product={contractProduct} scenario={scenario} selectedTermKey={contractTermKey} rows={contractRows} onCustomer={setContractCustomer} onProduct={setContractProduct} onScenario={setScenario} onTerm={setContractTermKey} />}
      {activeTab === "parameters" && <CostParametersView data={data} />}

      <section className="data-caveat economic-caveat"><AlertTriangle size={18} /><div><strong>Margen directo, no utilidad neta</strong><p>El margen mostrado resta únicamente el costo de producto al precio. No incluye costos de máquina, capacidad adicional, inventario, impuestos ni otros gastos. Esos parámetros se muestran separados para evitar doble conteo y se integrarán cuando exista un plan de producción.</p></div></section>
    </>}
  </div>;
}

function termKey(term: { contract_code: string; flexibility: EconomicNumericValue }) {
  return `${term.contract_code}:${String(term.flexibility)}`;
}

function EconomicMetric({ icon, label, value, detail, loading }: { icon: ReactNode; label: string; value: string | undefined; detail: string; loading: boolean }) {
  return <article><span className="resource-metric-icon economic">{icon}</span><div><small>{label}</small><strong>{loading ? "…" : value ?? "—"}</strong><p>{detail}</p></div></article>;
}

type MarginRow = { period: number; price: number; cost: number; margin: number; marginPct: number; demand: number; isProfitable: boolean };

function NonContractMarginView({ data, products, markets, product, market, scenario, rows, onProduct, onMarket, onScenario }: { data: EconomicAnalysisOverview; products: string[]; markets: string[]; product: string; market: string; scenario: number; rows: MarginRow[]; onProduct: (value: string) => void; onMarket: (value: string) => void; onScenario: (value: number) => void }) {
  const eligibleRows = rows.filter((item) => item.isProfitable);
  const eligibleDemand = eligibleRows.reduce((total, item) => total + item.demand, 0);
  const potentialRevenue = eligibleRows.reduce((total, item) => total + item.price * item.demand, 0);
  const potentialContribution = eligibleRows.reduce((total, item) => total + item.margin * item.demand, 0);
  return <section className="economic-panel">
    <EconomicHeading eyebrow="Oportunidad de mercado" title="Margen no contractual" description="Identifica periodos económicamente atractivos antes de considerar capacidad, máquinas e inventario." />
    <div className="commercial-filters"><TextSelect label="Producto" value={product} options={products} onChange={onProduct} /><TextSelect label="Mercado" value={market} options={markets} onChange={onMarket} /><NumberSelect label="Escenario" value={scenario} options={data.scenarios} onChange={onScenario} /></div>
    <div className="economic-summary"><article><small>Demanda elegible</small><strong>{number(eligibleDemand)}</strong><span>solo periodos con margen positivo</span></article><article><small>Ingreso potencial</small><strong>{usd(potentialRevenue)}</strong><span>sin restricción de capacidad</span></article><article><small>Contribución directa potencial</small><strong className={potentialContribution >= 0 ? "positive-value" : "negative-value"}>{usd(potentialContribution)}</strong><span>antes de otros costos</span></article></div>
    <EconomicChart data={rows} priceKey="price" priceName="Precio" />
    <EconomicTable headers={["Periodo", "Demanda", "Precio USD", "Costo producto", "Margen directo", "Margen %", "Decisión preliminar"]} rows={rows.map((item) => [item.period, number(item.demand), usd(item.price, 4), usd(item.cost, 4), usd(item.margin, 4), marginPercent(item.marginPct), item.isProfitable ? "Evaluar producción" : "No rentable"])} statusIndex={6} />
    <p className="economic-footnote">La contribución potencial supone atender toda la demanda rentable del escenario. El optimizador decidirá cuánto puede producirse realmente.</p>
  </section>;
}

type ContractRow = { period: number; basePrice: number; effectivePrice: number; cost: number; margin: number; marginPct: number; demand: number; revenue: number; directCost: number; contribution: number; market: string };

function ContractEconomicsView({ data, customers, products, terms, customer, product, scenario, selectedTermKey, rows, onCustomer, onProduct, onScenario, onTerm }: { data: EconomicAnalysisOverview; customers: string[]; products: string[]; terms: EconomicAnalysisOverview["contract_terms"]; customer: string; product: string; scenario: number; selectedTermKey: string; rows: ContractRow[]; onCustomer: (value: string) => void; onProduct: (value: string) => void; onScenario: (value: number) => void; onTerm: (value: string) => void }) {
  const selectedTerm = terms.find((item) => termKey(item) === selectedTermKey) ?? terms[0];
  const totalDemand = rows.reduce((total, item) => total + item.demand, 0);
  const revenue = rows.reduce((total, item) => total + item.revenue, 0);
  const contribution = rows.reduce((total, item) => total + item.contribution, 0);
  const termOptions = terms.map((item) => ({ value: termKey(item), label: `${item.contract_code} · flex. ${percent(item.flexibility)} · desc. ${percent(item.discount)}` }));
  return <section className="economic-panel">
    <EconomicHeading eyebrow="Compromiso obligatorio" title="Economía contractual" description="Calcula el ingreso y margen directo de la demanda que la fábrica debe cumplir, aplicando la condición contractual seleccionada." />
    <div className="commercial-filters contract-economic-filters"><TextSelect label="Cliente" value={customer} options={customers} onChange={onCustomer} /><TextSelect label="Producto" value={product} options={products} onChange={onProduct} /><NumberSelect label="Escenario" value={scenario} options={data.scenarios} onChange={onScenario} /><LabeledSelect label="Condición" value={selectedTermKey} options={termOptions} onChange={onTerm} /></div>
    <div className="economic-summary"><article><small>Demanda obligatoria</small><strong>{number(totalDemand)}</strong><span>escenario {scenario}</span></article><article><small>Ingreso contractual</small><strong>{usd(revenue)}</strong><span>descuento {percent(selectedTerm?.discount)}</span></article><article><small>Contribución directa</small><strong className={contribution >= 0 ? "positive-value" : "negative-value"}>{usd(contribution)}</strong><span>debe cumplirse aunque sea negativa</span></article></div>
    <EconomicChart data={rows.map((item) => ({ ...item, price: item.effectivePrice }))} priceKey="price" priceName="Precio efectivo" />
    <EconomicTable headers={["Periodo", "Demanda", "Precio base", "Precio con descuento", "Costo producto", "Margen directo", "Mercado"]} rows={rows.map((item) => [item.period, number(item.demand), usd(item.basePrice, 4), usd(item.effectivePrice, 4), usd(item.cost, 4), usd(item.margin, 4), item.market])} />
    <p className="economic-footnote">La flexibilidad se conserva como condición contractual. No reduce la demanda obligatoria acordada para este proyecto.</p>
  </section>;
}

function CostParametersView({ data }: { data: EconomicAnalysisOverview }) {
  return <section className="economic-panel">
    <EconomicHeading eyebrow="Valores originales interpretados en USD" title="Parámetros de costo" description="Presenta cada familia por separado porque su base de aplicación se incorporará con las variables del plan de producción." />
    <div className="cost-parameter-grid"><section><div className="cost-section-heading"><Boxes size={18} /><div><strong>Costos por producto</strong><small>Costo directo, lote e inventario inicial</small></div></div><div className="product-cost-grid">{data.product_costs.map((item) => <article key={item.product_code}><span>{item.product_code}</span><div><small>Costo interpretado</small><strong>{usd(item.product_cost, 4)}</strong><p>Lote mínimo: {number(item.minimum_lot_size)} · Stock inicial: {number(item.initial_stock)}</p></div></article>)}</div></section><section><div className="cost-section-heading"><Factory size={18} /><div><strong>Costos por máquina</strong><small>Parámetros base e incremental</small></div></div><div className="resource-table machine-cost-table"><table><thead><tr><th>Máquina</th><th>Costo</th><th>Incremental</th></tr></thead><tbody>{data.machine_costs.map((item) => <tr key={item.machine_code}><td><span className="table-code">{item.machine_code}</span></td><td>{usd(item.cost, 4)}</td><td>{usd(item.incremental_cost, 4)}</td></tr>)}</tbody></table></div></section></div>
    <div className="holding-parameter"><CircleDollarSign size={20} /><div><small>Parámetro de almacenamiento</small><strong>{usd(data.summary.holding_cost, 6)}</strong><p>Se aplicará al inventario cuando el modelo defina con precisión su base temporal y cuantitativa.</p></div></div>
    <div className="cost-boundary"><AlertTriangle size={17} /><p>Los costos de máquina y almacenamiento no se suman todavía al costo del producto. Hacerlo sin conocer las cantidades producidas, el uso de capacidad y el inventario generaría doble conteo o una cifra sin base compatible.</p></div>
  </section>;
}

function EconomicHeading({ eyebrow, title, description }: { eyebrow: string; title: string; description: string }) {
  return <div className="commercial-heading"><div><p className="eyebrow">{eyebrow}</p><h2>{title}</h2><p>{description}</p></div></div>;
}

function TextSelect({ label, value, options, onChange }: { label: string; value: string; options: string[]; onChange: (value: string) => void }) {
  return <label>{label}<select value={value} onChange={(event) => onChange(event.target.value)}>{options.map((option) => <option value={option} key={option}>{option}</option>)}</select></label>;
}

function NumberSelect({ label, value, options, onChange }: { label: string; value: number; options: number[]; onChange: (value: number) => void }) {
  return <label>{label}<select value={value} onChange={(event) => onChange(Number(event.target.value))}>{options.map((option) => <option value={option} key={option}>{label} {option}</option>)}</select></label>;
}

function LabeledSelect({ label, value, options, onChange }: { label: string; value: string; options: Array<{ value: string; label: string }>; onChange: (value: string) => void }) {
  return <label>{label}<select value={value} onChange={(event) => onChange(event.target.value)}>{options.map((option) => <option value={option.value} key={option.value}>{option.label}</option>)}</select></label>;
}

function EconomicChart({ data, priceKey, priceName }: { data: object[]; priceKey: string; priceName: string }) {
  return <div className="commercial-chart economic-chart"><ResponsiveContainer width="100%" height="100%"><LineChart data={data} margin={{ top: 10, right: 20, left: 0, bottom: 0 }}><CartesianGrid stroke="#e9edf3" strokeDasharray="3 3" /><XAxis dataKey="period" tick={{ fontSize: 10, fill: "#77869a" }} /><YAxis tick={{ fontSize: 9, fill: "#77869a" }} tickFormatter={(value) => `$${number(value, 2)}`} /><Tooltip formatter={(value) => usd(value as number, 4)} /><Legend wrapperStyle={{ fontSize: "10px" }} /><Line type="monotone" dataKey={priceKey} name={priceName} stroke="#3478dd" strokeWidth={2} dot={{ r: 2 }} /><Line type="monotone" dataKey="cost" name="Costo producto" stroke="#e49a32" strokeWidth={2} dot={{ r: 2 }} /><Line type="monotone" dataKey="margin" name="Margen directo" stroke="#19a58e" strokeWidth={2} dot={{ r: 2 }} /></LineChart></ResponsiveContainer></div>;
}

function EconomicTable({ headers, rows, statusIndex }: { headers: string[]; rows: Array<Array<string | number>>; statusIndex?: number }) {
  return <div className="resource-table commercial-table economic-table"><table><thead><tr>{headers.map((header) => <th key={header}>{header}</th>)}</tr></thead><tbody>{rows.map((row, rowIndex) => <tr key={rowIndex}>{row.map((cell, cellIndex) => <td key={`${rowIndex}-${cellIndex}`}>{statusIndex === cellIndex ? <span className={String(cell).startsWith("No") ? "economic-status negative" : "economic-status positive"}>{cell}</span> : cell}</td>)}</tr>)}</tbody></table></div>;
}
