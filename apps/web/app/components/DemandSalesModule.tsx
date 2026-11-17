"use client";

import { ModuleGuide, ModuleRecovery } from "./ModuleGuide";

import { authenticatedFetch } from "../lib/api";

import { useCallback, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import {
  AlertTriangle, BadgePercent, BarChart3, BriefcaseBusiness, Database,
  RefreshCw, Store, TrendingUp, UsersRound,
} from "lucide-react";
import {
  Bar, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer,
  Tooltip, XAxis, YAxis,
} from "recharts";

import type {
  CommercialDataOverview,
  CommercialNumericValue,
} from "../lib/commercial-data-types";

const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";
type CommercialTab = "non-contract" | "contract" | "scenarios";

function numeric(value: CommercialNumericValue | null | undefined) {
  const parsed = Number(value ?? 0);
  return Number.isFinite(parsed) ? parsed : 0;
}

function formatNumber(value: CommercialNumericValue | null | undefined, digits = 2) {
  return numeric(value).toLocaleString("es-PE", { maximumFractionDigits: digits });
}

function formatUsd(value: CommercialNumericValue | null | undefined, digits = 2) {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(numeric(value));
}

function formatPercent(value: CommercialNumericValue | null | undefined) {
  return `${(numeric(value) * 100).toLocaleString("es-PE", { maximumFractionDigits: 2 })}%`;
}

function formatDate(value: string) {
  return new Date(value).toLocaleString("es-PE", { dateStyle: "medium", timeStyle: "short" });
}

export function DemandSalesModule() {
  const [data, setData] = useState<CommercialDataOverview | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<CommercialTab>("non-contract");
  const [nonContractProduct, setNonContractProduct] = useState("");
  const [nonContractMarket, setNonContractMarket] = useState("");
  const [contractCustomer, setContractCustomer] = useState("");
  const [contractProduct, setContractProduct] = useState("");
  const [scenario, setScenario] = useState(1);

  const loadCommercialData = useCallback(async () => {
    setIsLoading(true);
    try {
      const response = await authenticatedFetch(`${apiBaseUrl}/commercial-data/overview`, { cache: "no-store" });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail ?? "No se pudieron consultar la demanda y las ventas.");
      const overview = payload as CommercialDataOverview;
      const firstPrice = overview.non_contract_prices[0];
      const firstForecast = overview.contract_forecasts[0];
      setData(overview);
      setNonContractProduct((current) => overview.non_contract_prices.some((item) => item.product_code === current) ? current : firstPrice?.product_code ?? "");
      setNonContractMarket((current) => overview.non_contract_prices.some((item) => item.market_code === current) ? current : firstPrice?.market_code ?? "");
      setContractCustomer((current) => overview.contract_forecasts.some((item) => item.customer_code === current) ? current : firstForecast?.customer_code ?? "");
      setContractProduct((current) => overview.contract_forecasts.some((item) => item.product_code === current) ? current : firstForecast?.product_code ?? "");
      setScenario((current) => overview.scenarios.some((item) => item.scenario === current) ? current : overview.scenarios[0]?.scenario ?? 1);
      setError(null);
    } catch (loadError) {
      setData(null);
      setError(loadError instanceof Error ? loadError.message : "No se pudieron consultar la demanda y las ventas.");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => { loadCommercialData(); }, [loadCommercialData]);

  const nonContractProducts = useMemo(() => data ? Array.from(new Set(data.non_contract_prices.map((item) => item.product_code))) : [], [data]);
  const nonContractMarkets = useMemo(() => data ? Array.from(new Set(data.non_contract_prices.filter((item) => item.product_code === nonContractProduct).map((item) => item.market_code))) : [], [data, nonContractProduct]);
  const contractCustomers = useMemo(() => data ? Array.from(new Set(data.contract_forecasts.map((item) => item.customer_code))) : [], [data]);
  const contractProducts = useMemo(() => data ? Array.from(new Set(data.contract_forecasts.filter((item) => item.customer_code === contractCustomer).map((item) => item.product_code))) : [], [data, contractCustomer]);

  useEffect(() => {
    if (nonContractMarkets.length && !nonContractMarkets.includes(nonContractMarket)) setNonContractMarket(nonContractMarkets[0]);
  }, [nonContractMarket, nonContractMarkets]);
  useEffect(() => {
    if (contractProducts.length && !contractProducts.includes(contractProduct)) setContractProduct(contractProducts[0]);
  }, [contractProduct, contractProducts]);

  const nonContractSeries = useMemo(() => {
    if (!data) return [];
    const prices = new Map(data.non_contract_prices
      .filter((item) => item.product_code === nonContractProduct && item.market_code === nonContractMarket)
      .map((item) => [item.period, numeric(item.sales_price)]));
    const demands = new Map(data.non_contract_demands
      .filter((item) => item.product_code === nonContractProduct && item.market_code === nonContractMarket && item.scenario === scenario)
      .map((item) => [item.period, numeric(item.demand)]));
    return data.periods.map((period) => ({ period, demand: demands.get(period) ?? 0, price: prices.get(period) ?? 0 }));
  }, [data, nonContractMarket, nonContractProduct, scenario]);

  const contractSeries = useMemo(() => {
    if (!data) return [];
    const forecasts = new Map(data.contract_forecasts
      .filter((item) => item.customer_code === contractCustomer && item.product_code === contractProduct)
      .map((item) => [item.period, item]));
    const demands = new Map(data.contract_demands
      .filter((item) => item.customer_code === contractCustomer && item.product_code === contractProduct && item.scenario === scenario)
      .map((item) => [item.period, numeric(item.demand)]));
    return data.periods.map((period) => {
      const forecast = forecasts.get(period);
      return {
        period,
        forecast: numeric(forecast?.forecast),
        demand: demands.get(period) ?? 0,
        price: numeric(forecast?.base_sales_price),
        market: forecast?.market_code ?? "—",
      };
    });
  }, [contractCustomer, contractProduct, data, scenario]);

  return <div className="module-view demand-module-view">
    <section className="module-hero">
      <div className="module-hero-copy"><p className="eyebrow">Módulo 03</p><div className="module-title-row"><span><TrendingUp size={23} /></span><h1>Demanda y ventas</h1></div><p>Revisa cuántos productos podrían pedir los clientes y a qué precio, con o sin contrato.</p></div>
      <span className="module-status available"><span className="connection-dot" />Operativo</span>
    </section>
    <ModuleGuide moduleId="demand" />

    {data && <section className="active-source-strip"><Database size={17} /><div><small>Archivo activo</small><strong>{data.dataset.original_filename}</strong></div><span>{data.dataset.version}</span><span>Actualizado {formatDate(data.dataset.created_at)}</span><button type="button" onClick={loadCommercialData} disabled={isLoading} aria-label="Actualizar módulo"><RefreshCw size={16} className={isLoading ? "is-spinning" : ""} /></button></section>}

    <section className="resource-metric-grid" aria-label="Resumen comercial">
      <CommercialMetric icon={<Store size={19} />} label="Mercados" value={data?.summary.market_count} detail={`${data?.summary.price_count ?? 0} precios registrados`} loading={isLoading} />
      <CommercialMetric icon={<UsersRound size={19} />} label="Clientes" value={data?.summary.customer_count} detail={`${data?.summary.forecast_count ?? 0} pronósticos`} loading={isLoading} />
      <CommercialMetric icon={<BarChart3 size={19} />} label="Escenarios" value={data?.summary.scenario_count} detail={`${data?.summary.period_count ?? 0} periodos`} loading={isLoading} />
      <CommercialMetric icon={<TrendingUp size={19} />} label="Registros de demanda" value={(data?.summary.non_contract_demand_count ?? 0) + (data?.summary.contract_demand_count ?? 0)} detail="Contractual y no contractual" loading={isLoading} />
    </section>

    {error && <section className="resource-state error"><AlertTriangle size={24} /><div><strong>No se pudo abrir el módulo</strong><p>{error}</p></div><button type="button" onClick={loadCommercialData}>Reintentar</button></section>}
    {error && <ModuleRecovery needsPlan={false} />}
    {isLoading && !data && <section className="resource-state"><RefreshCw className="is-spinning" size={24} /><div><strong>Cargando demanda y ventas</strong><p>Buscando los datos del archivo activo.</p></div></section>}

    {data && <>
      <section className="resource-tabs" aria-label="Secciones comerciales">
        <button type="button" className={activeTab === "non-contract" ? "active" : ""} onClick={() => setActiveTab("non-contract")}><Store size={17} />Ventas sin contrato</button>
        <button type="button" className={activeTab === "contract" ? "active" : ""} onClick={() => setActiveTab("contract")}><BriefcaseBusiness size={17} />Pedidos con contrato</button>
        <button type="button" className={activeTab === "scenarios" ? "active" : ""} onClick={() => setActiveTab("scenarios")}><BadgePercent size={17} />Escenarios y condiciones</button>
      </section>

      {activeTab === "non-contract" && <NonContractView data={data} products={nonContractProducts} markets={nonContractMarkets} selectedProduct={nonContractProduct} selectedMarket={nonContractMarket} scenario={scenario} series={nonContractSeries} onProductChange={setNonContractProduct} onMarketChange={setNonContractMarket} onScenarioChange={setScenario} />}
      {activeTab === "contract" && <ContractView data={data} customers={contractCustomers} products={contractProducts} selectedCustomer={contractCustomer} selectedProduct={contractProduct} scenario={scenario} series={contractSeries} onCustomerChange={setContractCustomer} onProductChange={setContractProduct} onScenarioChange={setScenario} />}
      {activeTab === "scenarios" && <ScenariosView data={data} />}

      <section className="data-caveat commercial-caveat"><AlertTriangle size={18} /><div><strong>Demanda modelada, no ventas históricas</strong><p>Los valores son escenarios y pronósticos para planificación. No representan ventas realizadas ni producción histórica. Los precios se interpretan en USD por decisión del proyecto; la fuente original no declara la moneda.</p></div></section>
    </>}
  </div>;
}

function CommercialMetric({ icon, label, value, detail, loading }: { icon: ReactNode; label: string; value: number | undefined; detail: string; loading: boolean }) {
  return <article><span className="resource-metric-icon commercial">{icon}</span><div><small>{label}</small><strong>{loading ? "…" : value ?? 0}</strong><p>{detail}</p></div></article>;
}

type NonContractViewProps = {
  data: CommercialDataOverview;
  products: string[];
  markets: string[];
  selectedProduct: string;
  selectedMarket: string;
  scenario: number;
  series: Array<{ period: number; demand: number; price: number }>;
  onProductChange: (value: string) => void;
  onMarketChange: (value: string) => void;
  onScenarioChange: (value: number) => void;
};

function NonContractView({ data, products, markets, selectedProduct, selectedMarket, scenario, series, onProductChange, onMarketChange, onScenarioChange }: NonContractViewProps) {
  const totalDemand = series.reduce((total, item) => total + item.demand, 0);
  const averagePrice = series.length ? series.reduce((total, item) => total + item.price, 0) / series.length : 0;
  return <section className="commercial-panel">
    <CommercialHeading eyebrow="Mercado abierto" title="Demanda sin contrato" description="Compara la demanda del escenario seleccionado con el precio registrado para cada periodo." />
    <div className="commercial-filters"><SelectField label="Producto" value={selectedProduct} options={products} onChange={onProductChange} /><SelectField label="Mercado" value={selectedMarket} options={markets} onChange={onMarketChange} /><ScenarioSelect scenarios={data.scenarios.map((item) => item.scenario)} value={scenario} onChange={onScenarioChange} /></div>
    <div className="commercial-summary"><article><small>Demanda del escenario</small><strong>{formatNumber(totalDemand)}</strong><span>total del horizonte</span></article><article><small>Precio promedio</small><strong>{formatUsd(averagePrice, 4)}</strong><span>USD · supuesto del proyecto</span></article><article><small>Combinación</small><strong>{selectedProduct} · {selectedMarket}</strong><span>escenario {scenario}</span></article></div>
    <CommercialChart data={series} bars={[{ key: "demand", name: "Demanda", color: "#3478dd" }]} line={{ key: "price", name: "Precio", color: "#e49a32" }} />
    <CommercialTable headers={["Periodo", "Demanda", "Precio de venta USD"]} rows={series.map((item) => [item.period, formatNumber(item.demand), formatUsd(item.price, 4)])} />
  </section>;
}

type ContractViewProps = {
  data: CommercialDataOverview;
  customers: string[];
  products: string[];
  selectedCustomer: string;
  selectedProduct: string;
  scenario: number;
  series: Array<{ period: number; forecast: number; demand: number; price: number; market: string }>;
  onCustomerChange: (value: string) => void;
  onProductChange: (value: string) => void;
  onScenarioChange: (value: number) => void;
};

function ContractView({ data, customers, products, selectedCustomer, selectedProduct, scenario, series, onCustomerChange, onProductChange, onScenarioChange }: ContractViewProps) {
  const forecastTotal = series.reduce((total, item) => total + item.forecast, 0);
  const demandTotal = series.reduce((total, item) => total + item.demand, 0);
  const market = series.find((item) => item.market !== "—")?.market ?? "—";
  return <section className="commercial-panel">
    <CommercialHeading eyebrow="Acuerdos comerciales" title="Pedidos previstos con contrato" description="Contrasta el pronóstico base con la demanda publicada para el escenario seleccionado." />
    <div className="commercial-filters"><SelectField label="Cliente" value={selectedCustomer} options={customers} onChange={onCustomerChange} /><SelectField label="Producto" value={selectedProduct} options={products} onChange={onProductChange} /><ScenarioSelect scenarios={data.scenarios.map((item) => item.scenario)} value={scenario} onChange={onScenarioChange} /></div>
    <div className="commercial-summary"><article><small>Pronóstico total</small><strong>{formatNumber(forecastTotal)}</strong><span>horizonte completo</span></article><article><small>Demanda del escenario</small><strong>{formatNumber(demandTotal)}</strong><span>escenario {scenario}</span></article><article><small>Cliente y mercado</small><strong>{selectedCustomer} · {market}</strong><span>producto {selectedProduct}</span></article></div>
    <CommercialChart data={series} bars={[{ key: "forecast", name: "Pronóstico", color: "#35bda8" }, { key: "demand", name: "Demanda", color: "#3478dd" }]} line={{ key: "price", name: "Precio base", color: "#e49a32" }} />
    <CommercialTable headers={["Periodo", "Pronóstico", "Demanda", "Precio base USD", "Mercado"]} rows={series.map((item) => [item.period, formatNumber(item.forecast), formatNumber(item.demand), formatUsd(item.price, 4), item.market])} />
  </section>;
}

function ScenariosView({ data }: { data: CommercialDataOverview }) {
  return <section className="commercial-panel">
    <CommercialHeading eyebrow="Situaciones posibles de demanda" title="Escenarios y condiciones contractuales" description="Mantiene por separado la probabilidad publicada y la probabilidad normalizada usada para cálculos." />
    <div className="probability-totals"><article><small>Suma original</small><strong className="warning">{formatNumber(data.summary.source_probability_total, 4)}</strong><span>Valores publicados</span></article><article><small>Suma normalizada</small><strong>{formatNumber(data.summary.normalized_probability_total, 4)}</strong><span>Base probabilística</span></article><article><small>Escenarios</small><strong>{data.summary.scenario_count}</strong><span>Opciones de demanda</span></article></div>
    <div className="scenario-grid">{data.scenarios.map((item) => <article key={item.scenario}><div><span>Escenario {item.scenario}</span><strong>{formatPercent(item.normalized_probability)}</strong></div><div className="probability-track"><span style={{ width: `${numeric(item.normalized_probability) * 100}%` }} /></div><small>Original {formatPercent(item.source_probability)} · Normalizada {formatPercent(item.normalized_probability)}</small></article>)}</div>
    <div className="commercial-split"><section><div className="commercial-subheading"><BadgePercent size={18} /><div><strong>Flexibilidad y descuentos</strong><small>Condiciones originales del contrato</small></div></div><CommercialTable headers={["Contrato", "Cliente", "Flexibilidad", "Descuento"]} rows={data.contract_terms.map((item) => [item.contract_code, item.customer_code, formatPercent(item.flexibility), formatPercent(item.discount)])} /></section><section><div className="commercial-subheading"><Store size={18} /><div><strong>Relaciones comerciales</strong><small>Catálogos vinculados</small></div></div><div className="association-list">{data.markets.map((market) => { const products = data.product_markets.filter((item) => item.market_code === market).map((item) => item.product_code); const customers = data.customer_markets.filter((item) => item.market_code === market).map((item) => item.customer_code); return <article key={market}><span>{market}</span><div><strong>{products.length} productos</strong><small>{products.join(", ") || "Sin productos"} · Clientes: {customers.join(", ") || "ninguno"}</small></div></article>; })}</div></section></div>
  </section>;
}

function CommercialHeading({ eyebrow, title, description }: { eyebrow: string; title: string; description: string }) {
  return <div className="commercial-heading"><div><p className="eyebrow">{eyebrow}</p><h2>{title}</h2><p>{description}</p></div></div>;
}

function SelectField({ label, value, options, onChange }: { label: string; value: string; options: string[]; onChange: (value: string) => void }) {
  return <label>{label}<select value={value} onChange={(event) => onChange(event.target.value)}>{options.map((option) => <option value={option} key={option}>{option}</option>)}</select></label>;
}

function ScenarioSelect({ scenarios, value, onChange }: { scenarios: number[]; value: number; onChange: (value: number) => void }) {
  return <label>Escenario<select value={value} onChange={(event) => onChange(Number(event.target.value))}>{scenarios.map((item) => <option value={item} key={item}>Escenario {item}</option>)}</select></label>;
}

function CommercialChart({ data, bars, line }: { data: object[]; bars: Array<{ key: string; name: string; color: string }>; line: { key: string; name: string; color: string } }) {
  return <div className="commercial-chart"><ResponsiveContainer width="100%" height="100%"><ComposedChart data={data} margin={{ top: 10, right: 14, left: -12, bottom: 0 }}><CartesianGrid stroke="#e9edf3" strokeDasharray="3 3" /><XAxis dataKey="period" tick={{ fontSize: 12, fill: "#77869a" }} /><YAxis yAxisId="quantity" tick={{ fontSize: 12, fill: "#77869a" }} /><YAxis yAxisId="price" orientation="right" tick={{ fontSize: 12, fill: "#b17624" }} /><Tooltip /><Legend wrapperStyle={{ fontSize: "12px" }} />{bars.map((bar) => <Bar key={bar.key} yAxisId="quantity" dataKey={bar.key} name={bar.name} fill={bar.color} radius={[3, 3, 0, 0]} />)}<Line yAxisId="price" type="monotone" dataKey={line.key} name={line.name} stroke={line.color} strokeWidth={2} dot={{ r: 2 }} /></ComposedChart></ResponsiveContainer></div>;
}

function CommercialTable({ headers, rows }: { headers: string[]; rows: Array<Array<string | number>> }) {
  return <div className="resource-table commercial-table"><table><thead><tr>{headers.map((header) => <th scope="col" key={header}>{header}</th>)}</tr></thead><tbody>{rows.map((row, rowIndex) => <tr key={rowIndex}>{row.map((cell, cellIndex) => <td key={`${rowIndex}-${cellIndex}`}>{cell}</td>)}</tr>)}</tbody></table></div>;
}
