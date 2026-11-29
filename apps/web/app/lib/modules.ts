import {
  Activity,
  Settings2,
  BookOpen,
  Calculator,
  BarChart3,
  Boxes,
  CircleDollarSign,
  Clock3,
  PackageSearch,
  PlayCircle,
  Scale,
  ShieldCheck,
  Sparkles,
  TrendingUp,
  type LucideIcon,
} from "lucide-react";

export type ModuleDefinition = {
  id: string;
  number: string;
  name: string;
  short: string;
  description: string;
  dataSource: string;
  icon: LucideIcon;
  status: "available" | "planned";
};

export const modules: ModuleDefinition[] = [
  { id: "context", number: "00", name: "Contexto de la fábrica", short: "Contexto", description: "Conoce el caso empresarial, problemática, objetivo y límites ABR.", dataSource: "Dataset y supuestos", icon: BookOpen, status: "available" },
  { id: "model", number: "00", name: "Cómo se calcula el plan", short: "Modelo", description: "Formulación matemática completa: variables, F.O., restricciones y dominios.", dataSource: "Optimizador", icon: Calculator, status: "available" },
  { id: "etl", number: "01", name: "Carga y revisión de datos", short: "Cargar datos", description: "Carga un Excel, revisa su contenido y activa los datos para trabajar.", dataSource: "Sets · Operations · Sales", icon: ShieldCheck, status: "available" },
  { id: "products", number: "02", name: "Productos y maquinaria", short: "Catálogo", description: "Consulta productos, máquinas, tiempos y rutas de procesamiento.", dataSource: "Sets · Operations", icon: PackageSearch, status: "available" },
  { id: "demand", number: "03", name: "Demanda y ventas", short: "Demanda", description: "Consulta demanda mensual por mercado, producto, cliente y escenario.", dataSource: "Sales", icon: TrendingUp, status: "available" },
  { id: "costs", number: "04", name: "Costos y rentabilidad", short: "Costos", description: "Analiza costos modelados, ingresos, márgenes y utilización económica.", dataSource: "Operations · Sales", icon: CircleDollarSign, status: "available" },
  { id: "optimization", number: "05", name: "Optimización de producción", short: "Optimizar", description: "Prepara un plan de producción que cumpla pedidos y respete la capacidad.", dataSource: "Todas las tablas", icon: Sparkles, status: "available" },
  { id: "before-after", number: "05B", name: "Antes vs. Después y Estocástico", short: "Antes vs. Después", description: "Contrasta la corrida principal contra la referencia independiente y evalúa incertidumbre.", dataSource: "HiGHS · 6 escenarios", icon: Scale, status: "available" },
  { id: "planning", number: "06", name: "Planificación de maquinaria", short: "Planificar", description: "Asigna carga de trabajo y evalúa capacidad regular y tiempo extraordinario.", dataSource: "Resultados del optimizador", icon: Clock3, status: "available" },
  { id: "inventory", number: "07", name: "Inventarios", short: "Inventario", description: "Controla inventario inicial, producción, ventas, stock final y almacenamiento.", dataSource: "Resultados del optimizador", icon: Boxes, status: "available" },
  { id: "scenarios", number: "08", name: "Asistente", short: "Asistente", description: "Pregunta sobre un plan y explora cambios en sus condiciones.", dataSource: "Resultados del optimizador", icon: Activity, status: "available" },
  { id: "simulation", number: "09", name: "Simulador 3D de fábrica", short: "Simulador 3D", description: "Compara Antes vs. Después en 3D (integral y política aislada) y analiza KPIs.", dataSource: "Catálogo · resultados del optimizador", icon: PlayCircle, status: "available" },
  { id: "reports", number: "10", name: "Resultados, reportes y conclusiones", short: "Reportes", description: "Sintetiza conclusiones académicas y exporta reportes Excel y PDF.", dataSource: "Resultados del optimizador", icon: BarChart3, status: "available" },
  { id: "settings", number: "", name: "Configuración del sistema", short: "Configuración", description: "Define las unidades interpretadas y el estado del asistente.", dataSource: "Supuestos del proyecto", icon: Settings2, status: "available" },
];
