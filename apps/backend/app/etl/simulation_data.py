"""Read the optional simulation input sheets, preserving their proposed provenance."""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from openpyxl import load_workbook

SHEETS = {
    "Sim_Parametros": ("Parámetro", "Valor"),
    "Sim_Productos": ("Producto", "Descripción", "Cantidad total", "Cantidad por lote", "Intervalo de llegada", "Primera llegada", "Habilitado", "Origen / observación"),
    "Sim_Rutas": ("Producto", "Orden", "Etapa original", "Máquina propuesta", "Tiempo por unidad", "Unidad de tiempo", "Origen del tiempo", "Asignación"),
    "Sim_Maquinas": ("Máquina", "Productos en ruta", "Etapas propuestas", "Posición X", "Posición Z", "Procesos simultáneos", "Capacidad regular P1", "Capacidad extra P1", "Origen / nota"),
    "Sim_Traslados": ("Producto", "Orden origen", "Etapa origen", "Máquina origen", "Orden destino", "Etapa destino", "Máquina destino", "Tiempo de traslado", "Origen"),
    "Sim_Materiales": ("Código de material", "Descripción", "Stock inicial", "Unidad", "Reposición", "Origen / observación"),
    "Sim_Consumos": ("Producto", "Código de material", "Consumo por unidad de producto", "Unidad de consumo", "Origen / observación"),
}


class SimulationDataError(ValueError):
    pass


def _text(value: Any, where: str) -> str:
    if value is None or not str(value).strip():
        raise SimulationDataError(f"{where}: valor obligatorio vacío.")
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _number(value: Any, where: str, *, positive: bool = False, signed: bool = False) -> Decimal:
    try:
        if isinstance(value, bool):
            raise InvalidOperation
        result = Decimal(str(value))
    except (ValueError, InvalidOperation):
        raise SimulationDataError(f"{where}: se requiere un número válido.") from None
    if not result.is_finite() or abs(result) > Decimal('1000000000000') or (positive and result <= 0) or (not positive and not signed and result < 0):
        raise SimulationDataError(f"{where}: número fuera del rango permitido.")
    return result


def _integer(value: Any, where: str, *, positive: bool = False) -> int:
    number = _number(value, where, positive=positive)
    if number != number.to_integral_value():
        raise SimulationDataError(f"{where}: se requiere un número entero.")
    return int(number)


def read_simulation_data(path: Path, baseline: dict[str, list[dict[str, Any]]]) -> dict[str, Any] | None:
    workbook = load_workbook(path, read_only=True, data_only=False)
    try:
        present = set(SHEETS) & set(workbook.sheetnames)
        if not present:
            return None
        missing = set(SHEETS) - present
        if missing:
            raise SimulationDataError(f"Faltan hojas de simulación: {', '.join(sorted(missing))}.")
        tables: dict[str, list[dict[str, Any]]] = {}
        for name, headers in SHEETS.items():
            sheet = workbook[name]
            if sheet.max_row > 10000:
                raise SimulationDataError(f"{name}: demasiadas filas de simulación.")
            found = tuple(cell.value for cell in next(sheet.iter_rows(min_row=5, max_row=5, max_col=len(headers))))
            if found != headers:
                raise SimulationDataError(f"{name}: los encabezados de la fila 5 no coinciden con la plantilla.")
            parsed = []
            for row_number, row in enumerate(sheet.iter_rows(min_row=6, max_col=len(headers)), start=6):
                if all(cell.value is None for cell in row):
                    continue
                if any(cell.data_type == 'f' for cell in row):
                    raise SimulationDataError(f"{name}, fila {row_number}: usa valores en lugar de fórmulas.")
                parsed.append({**dict(zip(headers, (cell.value for cell in row))), '_row': row_number})
            tables[name] = parsed
    finally:
        workbook.close()

    def location(name: str, row: dict[str, Any]) -> str:
        return f"{name}, fila {row['_row']}"
    params: dict[str, Any] = {}
    for row in tables['Sim_Parametros']:
        key = _text(row['Parámetro'], location('Sim_Parametros', row))
        if key in params:
            raise SimulationDataError(f"Sim_Parametros: parámetro duplicado {key}.")
        params[key] = row['Valor']
    transport = _number(params.get('Tiempo de traslado'), 'Sim_Parametros, Tiempo de traslado', positive=True)
    if _text(params.get('Disciplina de cola'), 'Sim_Parametros, Disciplina de cola').upper() != 'FIFO':
        raise SimulationDataError('Sim_Parametros: solo se admite la disciplina FIFO.')
    if _integer(params.get('Máquinas en paralelo'), 'Sim_Parametros, Máquinas en paralelo', positive=True) != 1:
        raise SimulationDataError('Sim_Parametros: solo se admite una operación simultánea por máquina.')
    if _text(params.get('Disponibilidad'), 'Sim_Parametros, Disponibilidad').casefold() != 'continua':
        raise SimulationDataError('Sim_Parametros: solo se admite disponibilidad continua.')
    if _text(params.get('Capacidad de colas'), 'Sim_Parametros, Capacidad de colas').casefold() != 'sin límite':
        raise SimulationDataError('Sim_Parametros: solo se admiten colas sin límite.')
    if _text(params.get('Tiempo de proceso'), 'Sim_Parametros, Tiempo de proceso') != 'Tiempo por unidad × cantidad':
        raise SimulationDataError('Sim_Parametros: solo se admite tiempo por unidad multiplicado por cantidad.')
    if _integer(params.get('Periodo de capacidad'), 'Sim_Parametros, Periodo de capacidad', positive=True) != 1:
        raise SimulationDataError('Sim_Parametros: la capacidad mostrada corresponde al periodo 1.')
    first_default = _number(params.get('Inicio de llegadas'), 'Sim_Parametros, Inicio de llegadas')
    limit = _integer(params.get('Límite de demostración'), 'Sim_Parametros, Límite de demostración', positive=True)
    if limit > 500:
        raise SimulationDataError('Sim_Parametros: el límite no puede superar 500 lotes.')
    speed = _number(params.get('Velocidad visual'), 'Sim_Parametros, Velocidad visual', positive=True)
    if speed not in (Decimal('1'), Decimal('5'), Decimal('20'), Decimal('100')):
        raise SimulationDataError('Sim_Parametros: las velocidades disponibles son 1, 5, 20 y 100.')

    products = {_text(row['Product'], 'Products'): row for row in baseline['Products']}
    machines = {_text(row['Machine'], 'Machines') for row in baseline['Machines']}
    stages = {(str(row['Product']), int(row['Stage'])): int(row['Order']) for row in baseline['Products_Stages']}
    compatible = {(str(row['Product']), str(row['Machine'])) for row in baseline['Products_Machines']}
    times = {(str(row['Product']), str(row['Machine'])): Decimal(str(row['Production time'])) for row in baseline['Op_Times_Costs']}
    capacities = {str(row['Machine']): (Decimal(str(row['Regular time'])), Decimal(str(row['Overtime']))) for row in baseline['Op_Capacities'] if int(row['Period']) == 1}
    profiles: dict[str, dict[str, Any]] = {}
    for row in tables['Sim_Productos']:
        loc = location('Sim_Productos', row); code = _text(row['Producto'], loc)
        if code not in products or code in profiles: raise SimulationDataError(f'{loc}: producto inexistente o duplicado {code}.')
        enabled = _text(row['Habilitado'], loc).casefold()
        if enabled not in ('sí', 'si', 'no'): raise SimulationDataError(f'{loc}: Habilitado debe ser Sí o No.')
        first_arrival = first_default if row['Primera llegada'] in (None, '') else _number(row['Primera llegada'], loc)
        profiles[code] = {'code': code, 'enabled': enabled != 'no', 'quantity': str(_number(row['Cantidad total'], loc, positive=True)), 'batchSize': str(_number(row['Cantidad por lote'], loc, positive=True)), 'arrivalInterval': str(_number(row['Intervalo de llegada'], loc, positive=True)), 'firstArrival': str(first_arrival), 'origin': _text(row['Origen / observación'], loc), 'operations': []}
    if set(profiles) != set(products): raise SimulationDataError('Sim_Productos debe contener una fila por cada producto del dataset.')
    route_keys: set[tuple[str, int]] = set()
    for row in tables['Sim_Rutas']:
        loc = location('Sim_Rutas', row); code = _text(row['Producto'], loc); stage = _integer(row['Etapa original'], loc, positive=True); order = _integer(row['Orden'], loc, positive=True); machine = _text(row['Máquina propuesta'], loc)
        key = (code, stage); time = _number(row['Tiempo por unidad'], loc, positive=True)
        if key in route_keys or stages.get(key) != order: raise SimulationDataError(f'{loc}: etapa u orden inexistente, duplicado o diferente de Sets.')
        if (code, machine) not in compatible or (code, machine) not in times: raise SimulationDataError(f'{loc}: máquina {machine} no compatible con {code} o sin tiempo.')
        if time != times[code, machine]: raise SimulationDataError(f'{loc}: el tiempo difiere de Operations / Op_Times_Costs.')
        route_keys.add(key); profiles[code]['operations'].append({'stage': stage, 'order': order, 'machine': machine, 'timePerUnit': str(time), 'origin': _text(row['Asignación'], loc)})
    if route_keys != set(stages): raise SimulationDataError('Sim_Rutas debe incluir todas las etapas registradas en Sets.')
    for profile in profiles.values():
        profile['operations'].sort(key=lambda item: (item['order'], item['stage']))
        if len({op['order'] for op in profile['operations']}) != len(profile['operations']): raise SimulationDataError(f"Sim_Rutas: órdenes de etapa duplicados para {profile['code']}.")
        assigned = [op["machine"] for op in profile["operations"]]
        required = {machine for (product, machine), time in times.items() if product == profile["code"] and time > 0}
        if len(set(assigned)) != len(assigned) or set(assigned) != required:
            raise SimulationDataError(f"Sim_Rutas: {profile['code']} debe usar una sola vez cada máquina con tiempo positivo en Operations.")
    positions: dict[str, dict[str, Any]] = {}
    for row in tables['Sim_Maquinas']:
        loc=location('Sim_Maquinas',row); code=_text(row['Máquina'],loc)
        if code not in machines or code in positions: raise SimulationDataError(f'{loc}: máquina inexistente o duplicada {code}.')
        if _integer(row['Procesos simultáneos'],loc,positive=True)!=1: raise SimulationDataError(f'{loc}: solo se admite una operación simultánea por máquina.')
        if code not in capacities or (_number(row['Capacidad regular P1'],loc), _number(row['Capacidad extra P1'],loc)) != capacities[code]: raise SimulationDataError(f'{loc}: las capacidades de referencia difieren de Operations, periodo 1.')
        positions[code]={'x': str(_number(row['Posición X'],loc,signed=True)), 'z': str(_number(row['Posición Z'],loc,signed=True)), 'origin': _text(row['Origen / nota'],loc)}
    if set(positions)!=machines: raise SimulationDataError('Sim_Maquinas debe contener una fila por cada máquina del dataset.')
    if len({(Decimal(item['x']), Decimal(item['z'])) for item in positions.values()}) != len(positions): raise SimulationDataError('Sim_Maquinas contiene posiciones duplicadas.')
    transfers: set[tuple[str,int,int]] = set()
    for row in tables['Sim_Traslados']:
        loc=location('Sim_Traslados',row); code=_text(row['Producto'],loc); a=_integer(row['Orden origen'],loc,positive=True); b=_integer(row['Orden destino'],loc,positive=True)
        key=(code,a,b)
        if code not in profiles or key in transfers: raise SimulationDataError(f'{loc}: producto inexistente o traslado duplicado.')
        ops=profiles[code]['operations']; pair=next(((x,y) for x,y in zip(ops,ops[1:]) if x['order']==a and y['order']==b),None)
        if not pair or pair[0]['stage']!=_integer(row['Etapa origen'],loc,positive=True) or pair[1]['stage']!=_integer(row['Etapa destino'],loc,positive=True) or pair[0]['machine']!=_text(row['Máquina origen'],loc) or pair[1]['machine']!=_text(row['Máquina destino'],loc): raise SimulationDataError(f'{loc}: el traslado no coincide con etapas y máquinas consecutivas de Sim_Rutas.')
        pair[0]['transferTime'] = str(_number(row['Tiempo de traslado'],loc,positive=True)); pair[0]['transferOrigin'] = _text(row['Origen'],loc);transfers.add(key)
    expected={(p['code'],a['order'],b['order']) for p in profiles.values() for a,b in zip(p['operations'],p['operations'][1:])}
    if transfers!=expected: raise SimulationDataError('Sim_Traslados debe incluir cada tramo consecutivo de Sim_Rutas.')
    materials: dict[str, dict[str, Any]]={}
    for row in tables['Sim_Materiales']:
        loc=location('Sim_Materiales',row);code=_text(row['Código de material'],loc)
        if code in materials: raise SimulationDataError(f'{loc}: material duplicado {code}.')
        if _text(row['Reposición'],loc).casefold()!='sin reposición': raise SimulationDataError(f'{loc}: solo se admite material sin reposición.')
        materials[code]={'code':code,'description':_text(row['Descripción'],loc),'stock':str(_number(row['Stock inicial'],loc)), 'unit':_text(row['Unidad'],loc),'origin':_text(row['Origen / observación'],loc)}
    recipes: dict[str,list[dict[str,Any]]]=defaultdict(list);recipe_keys=set()
    for row in tables['Sim_Consumos']:
        loc=location('Sim_Consumos',row);code=_text(row['Producto'],loc);material=_text(row['Código de material'],loc); key=(code,material)
        if code not in profiles or material not in materials or key in recipe_keys: raise SimulationDataError(f'{loc}: producto o material inexistente, o consumo duplicado.')
        recipe_keys.add(key);recipes[code].append({'material':material,'perUnit':str(_number(row['Consumo por unidad de producto'],loc,positive=True)),'unit':_text(row['Unidad de consumo'],loc),'origin':_text(row['Origen / observación'],loc)})
    if set(recipes)!=set(profiles): raise SimulationDataError('Sim_Consumos debe indicar al menos un material para cada producto.')
    for code,profile in profiles.items(): profile['materials']=recipes[code]
    return {'schemaVersion':1,'transportTime':str(transport),'defaultFirstArrival':str(first_default),'maxLots':limit,'speed':str(speed),'products':list(profiles.values()),'machines':positions,'materials':list(materials.values()),'provenance':'Las asignaciones y parámetros proceden de hojas Sim_*; revisar su origen en el archivo.'}
