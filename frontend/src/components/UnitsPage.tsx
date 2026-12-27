import { useCallback, useEffect, useState } from 'react'
import { Badge } from '@astryxdesign/core/Badge'
import { Button } from '@astryxdesign/core/Button'
import { CheckboxInput } from '@astryxdesign/core/CheckboxInput'
import { CodeBlock } from '@astryxdesign/core/CodeBlock'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { Divider } from '@astryxdesign/core/Divider'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Heading } from '@astryxdesign/core/Heading'
import { HStack } from '@astryxdesign/core/HStack'
import { Selector } from '@astryxdesign/core/Selector'
import {
  pixel,
  proportional,
  Table,
  type TableColumn,
  useTableSortable,
  useTableSortableState,
} from '@astryxdesign/core/Table'
import { Text } from '@astryxdesign/core/Text'
import { TextInput } from '@astryxdesign/core/TextInput'
import { VStack } from '@astryxdesign/core/VStack'
import {
  api,
  type BenchmarkGroup,
  type RoomDetail,
  type StatRange,
  type UnitDossier,
  type UnitRow,
} from '../api'

interface UnitsPageProps {
  refreshSignal: number
  onError: (msg: string) => void
}

const BHK_OPTIONS = [
  { value: '', label: 'Any BHK' },
  { value: '1', label: '1 BHK' },
  { value: '2', label: '2 BHK' },
  { value: '3', label: '3 BHK' },
  { value: '4', label: '4 BHK' },
]

const ENTRY_OPTIONS = [
  { value: '', label: 'Any Entry' },
  { value: 'N', label: 'North (N)' },
  { value: 'NE', label: 'North-East (NE)' },
  { value: 'E', label: 'East (E)' },
  { value: 'SE', label: 'South-East (SE)' },
  { value: 'S', label: 'South (S)' },
  { value: 'SW', label: 'South-West (SW)' },
  { value: 'W', label: 'West (W)' },
  { value: 'NW', label: 'North-West (NW)' },
]

const KITCHEN_OPTIONS = [
  { value: '', label: 'Any Kitchen' },
  { value: 'SE', label: 'SE (Agni)' },
  { value: 'NW', label: 'NW' },
  { value: 'E', label: 'E' },
  { value: 'S', label: 'S' },
]

const GROUP_OPTIONS = [
  { value: 'project', label: 'Project' },
  { value: 'bhk', label: 'BHK' },
  { value: 'city', label: 'City' },
  { value: 'typology', label: 'Typology' },
]

function fmtRange(s?: StatRange): string {
  if (!s || s.median == null) return '—'
  if (s.min === s.max) return `${s.median}%`
  return `${s.median}% (${s.min}–${s.max})`
}

export function UnitsPage({ refreshSignal, onError }: UnitsPageProps) {
  const [groupBy, setGroupBy] = useState('project')
  const [benchmarks, setBenchmarks] = useState<BenchmarkGroup[]>([])

  // Unit filters
  const [bhk, setBhk] = useState('')
  const [minSqft, setMinSqft] = useState('')
  const [maxSqft, setMaxSqft] = useState('')
  const [maxLoad, setMaxLoad] = useState('')
  const [entry, setEntry] = useState('')
  const [kitchenVastu, setKitchenVastu] = useState('')
  const [cornerOnly, setCornerOnly] = useState(false)
  const [noWestBeds, setNoWestBeds] = useState(false)

  const [units, setUnits] = useState<UnitRow[]>([])
  const [dossier, setDossier] = useState<UnitDossier | null>(null)
  const [dossierOpen, setDossierOpen] = useState(false)

  const loadBench = useCallback(async () => {
    try {
      const res = await api.getBenchmark(groupBy)
      setBenchmarks(res.groups)
    } catch (e) {
      onError(e instanceof Error ? e.message : 'Failed to load benchmarks')
    }
  }, [groupBy, onError])

  const loadUnits = useCallback(async () => {
    try {
      const qs = new URLSearchParams()
      if (bhk) qs.set('bhk', bhk)
      if (minSqft) qs.set('min_carpet_sqft', minSqft)
      if (maxSqft) qs.set('max_carpet_sqft', maxSqft)
      if (maxLoad) qs.set('max_loading_pct', maxLoad)
      if (entry) qs.set('entry_facing', entry)
      if (kitchenVastu) qs.set('kitchen_vastu', kitchenVastu)
      if (cornerOnly) qs.set('corner_only', 'true')
      if (noWestBeds) qs.set('exclude_west_bedrooms', 'true')
      const rows = await api.getUnits(qs)
      setUnits(rows)
    } catch (e) {
      onError(e instanceof Error ? e.message : 'Failed to load units')
    }
  }, [bhk, minSqft, maxSqft, maxLoad, entry, kitchenVastu, cornerOnly, noWestBeds, onError])

  useEffect(() => {
    void loadBench()
  }, [loadBench, refreshSignal])

  useEffect(() => {
    void loadUnits()
  }, [loadUnits, refreshSignal])

  const openDossier = async (unitId: string) => {
    try {
      const d = await api.getUnitDossier(unitId)
      setDossier(d)
      setDossierOpen(true)
    } catch (e) {
      onError(e instanceof Error ? e.message : 'Could not load unit dossier')
    }
  }

  const { sortedData, sortConfig } = useTableSortableState<UnitRow>({
    data: units,
    defaultSort: [{ sortKey: 'loading_pct', direction: 'ascending' }],
  })
  const sortPlugin = useTableSortable<UnitRow>(sortConfig)

  const unitColumns: TableColumn<UnitRow>[] = [
    {
      key: 'project_name',
      header: 'Project',
      sortable: true,
      width: proportional(2.4, { minWidth: 210 }),
      renderCell: (u) => (
        <VStack gap={0.5}>
          <Text weight="medium">{u.project_name}</Text>
          <Text type="supporting" color="secondary">{u.level_label}</Text>
        </VStack>
      ),
    },
    {
      key: 'label',
      header: 'Unit',
      sortable: true,
      width: pixel(115),
      renderCell: (u) => <Text type="code">{u.label}</Text>,
    },
    {
      key: 'bhk',
      header: 'BHK',
      sortable: true,
      align: 'end',
      width: pixel(80),
      renderCell: (u) => <Text hasTabularNumbers>{u.bhk ?? '—'}</Text>,
    },
    {
      key: 'unit_carpet_sqft',
      header: 'Carpet (sf)',
      sortable: true,
      align: 'end',
      width: pixel(120),
      renderCell: (u) => <Text hasTabularNumbers>{Math.round(u.unit_carpet_sqft || 0).toLocaleString()}</Text>,
    },
    {
      key: 'loading_pct',
      header: 'Loading',
      sortable: true,
      align: 'end',
      width: pixel(105),
      renderCell: (u) => (
        <Text hasTabularNumbers>{u.loading_pct != null ? `${u.loading_pct.toFixed(1)}%` : '—'}</Text>
      ),
    },
    {
      key: 'floor_efficiency_pct',
      header: 'Floor Eff',
      sortable: true,
      align: 'end',
      width: pixel(105),
      renderCell: (u) => (
        <Text hasTabularNumbers>{u.floor_efficiency_pct != null ? `${u.floor_efficiency_pct.toFixed(1)}%` : '—'}</Text>
      ),
    },
    {
      key: 'entry_facing',
      header: 'Entry',
      sortable: true,
      width: pixel(90),
      renderCell: (u) => <Text>{u.entry_facing === 'UNKNOWN' ? '—' : u.entry_facing}</Text>,
    },
    {
      key: 'vastu',
      header: 'Kit / MBed',
      width: pixel(115),
      renderCell: (u) => (
        <Text type="code">
          {u.vastu_highlights?.kitchen || '—'} / {u.vastu_highlights?.master_bedroom || '—'}
        </Text>
      ),
    },
    {
      key: 'action',
      header: '',
      align: 'end',
      width: pixel(96),
      renderCell: (u) => (
        <Button label="Dossier" size="sm" variant="ghost" onClick={() => void openDossier(u.unit_id)} />
      ),
    },
  ]

  const benchColumns: TableColumn<BenchmarkGroup>[] =
    groupBy === 'bhk'
      ? [
          { key: 'group', header: 'BHK', width: proportional(1.5, { minWidth: 140 }), renderCell: (g) => <Text weight="medium">{g.group}</Text> },
          { key: 'unit_count', header: 'Units', align: 'end', width: pixel(80) },
          {
            key: 'carpet',
            header: 'Median Carpet',
            align: 'end',
            width: pixel(140),
            renderCell: (g) => (
              <Text hasTabularNumbers>
                {g.carpet_sqft?.median != null ? `${Math.round(g.carpet_sqft.median).toLocaleString()} sf` : '—'}
              </Text>
            ),
          },
          { key: 'loading', header: 'Loading %', align: 'end', width: pixel(140), renderCell: (g) => <Text hasTabularNumbers>{fmtRange(g.loading_pct)}</Text> },
          { key: 'eff', header: 'Floor Eff %', align: 'end', width: pixel(140), renderCell: (g) => <Text hasTabularNumbers>{fmtRange(g.floor_efficiency_pct)}</Text> },
          { key: 'core', header: 'Core %', align: 'end', width: pixel(120), renderCell: (g) => <Text hasTabularNumbers>{fmtRange(g.core_ratio_pct)}</Text> },
        ]
      : [
          { key: 'group', header: 'Group', width: proportional(2.2, { minWidth: 210 }), renderCell: (g) => <Text weight="medium">{g.label || g.group}</Text> },
          { key: 'unit_count', header: 'Units', align: 'end', width: pixel(76) },
          { key: 'eff', header: 'Floor Eff %', align: 'end', width: pixel(120), renderCell: (g) => <Text hasTabularNumbers>{fmtRange(g.floor_efficiency_pct)}</Text> },
          { key: 'core', header: 'Core %', align: 'end', width: pixel(110), renderCell: (g) => <Text hasTabularNumbers>{fmtRange(g.core_ratio_pct)}</Text> },
          { key: 'corr', header: 'Corridor %', align: 'end', width: pixel(115), renderCell: (g) => <Text hasTabularNumbers>{fmtRange(g.corridor_ratio_pct)}</Text> },
          { key: 'load', header: 'Loading %', align: 'end', width: pixel(120), renderCell: (g) => <Text hasTabularNumbers>{fmtRange(g.loading_pct)}</Text> },
          {
            key: 'upl',
            header: 'Units / Lift',
            align: 'end',
            width: pixel(105),
            renderCell: (g) => <Text hasTabularNumbers>{g.units_per_lift?.median ?? '—'}</Text>,
          },
        ]

  const roomColumns: TableColumn<RoomDetail>[] = [
    { key: 'raw_label', header: 'Room', width: proportional(1.6, { minWidth: 150 }), renderCell: (r) => <Text weight="medium">{r.raw_label}</Text> },
    { key: 'role', header: 'Role', width: pixel(135), renderCell: (r) => <Text type="code">{r.role}</Text> },
    {
      key: 'area_sqm',
      header: 'Area',
      align: 'end',
      width: pixel(145),
      renderCell: (r) => <Text hasTabularNumbers>{r.area_sqm} m² ({Math.round(r.area_sqft)} sf)</Text>,
    },
    {
      key: 'dims',
      header: 'W × L (m)',
      align: 'end',
      width: pixel(110),
      renderCell: (r) => <Text hasTabularNumbers>{r.width_m} × {r.length_m}</Text>,
    },
    { key: 'aspect_ratio', header: 'Aspect', align: 'end', width: pixel(80) },
    { key: 'vastu_quadrant', header: 'Vastu', width: pixel(85), renderCell: (r) => <Text type="code">{r.vastu_quadrant}</Text> },
    {
      key: 'ext',
      header: 'Exterior',
      width: pixel(95),
      renderCell: (r) => <Text type="code">{r.exterior_faces.join(', ') || '—'}</Text>,
    },
  ]

  const resetFilters = () => {
    setBhk('')
    setMinSqft('')
    setMaxSqft('')
    setMaxLoad('')
    setEntry('')
    setKitchenVastu('')
    setCornerOnly(false)
    setNoWestBeds(false)
  }

  return (
    <VStack gap={6}>
      {/* Portfolio Benchmarks */}
      <VStack gap={3}>
        <HStack justify="between" align="end" wrap="wrap" gap={3}>
          <VStack gap={0.5}>
            <Heading level={3}>Efficiency Benchmarks</Heading>
            <Text type="supporting" color="secondary">
              Median and min–max spread across typical floor plates.
            </Text>
          </VStack>
          <Selector
            label="Group by"
            size="sm"
            width={180}
            options={GROUP_OPTIONS}
            value={groupBy}
            onChange={(v) => v && setGroupBy(v)}
          />
        </HStack>

        <Table
          data={benchmarks}
          columns={benchColumns}
          idKey="group"
          hasHover
          emptyState={<EmptyState title="No benchmark data" description="Ingest at least one building to compute benchmarks." isCompact />}
        />
      </VStack>

      <Divider />

      {/* Unit Explorer */}
      <VStack gap={4}>
        <VStack gap={0.5}>
          <Heading level={3}>Unit Explorer ({units.length})</Heading>
          <Text type="supporting" color="secondary">
            Filter apartments by size, loading %, entry direction, and Vastu — click any column header to sort, or open a room-by-room dossier.
          </Text>
        </VStack>

        <HStack gap={3} wrap="wrap" align="end">
          <Selector label="BHK" size="sm" width={120} options={BHK_OPTIONS} value={bhk} onChange={(v) => setBhk(v ?? '')} />
          <TextInput label="Min sq ft" size="sm" width={115} value={minSqft} onChange={setMinSqft} placeholder="800" />
          <TextInput label="Max sq ft" size="sm" width={115} value={maxSqft} onChange={setMaxSqft} placeholder="2500" />
          <TextInput label="Max Load %" size="sm" width={115} value={maxLoad} onChange={setMaxLoad} placeholder="45" />
          <Selector label="Entry" size="sm" width={145} options={ENTRY_OPTIONS} value={entry} onChange={(v) => setEntry(v ?? '')} />
          <Selector label="Kitchen Vastu" size="sm" width={145} options={KITCHEN_OPTIONS} value={kitchenVastu} onChange={(v) => setKitchenVastu(v ?? '')} />
          <CheckboxInput label="Corner only" size="sm" value={cornerOnly} onChange={setCornerOnly} />
          <CheckboxInput label="No West beds" size="sm" value={noWestBeds} onChange={setNoWestBeds} />
          <Button label="Reset" size="sm" variant="ghost" onClick={resetFilters} />
        </HStack>

        <Table<UnitRow>
          data={sortedData}
          columns={unitColumns}
          idKey="unit_id"
          hasHover
          plugins={{ sort: sortPlugin }}
          emptyState={<EmptyState title="No matching units" description="Try relaxing one of the filters above." isCompact />}
        />
      </VStack>

      {/* Unit Dossier Modal */}
      <Dialog isOpen={dossierOpen} onOpenChange={setDossierOpen} width={880} maxHeight="85dvh" padding={5}>
        {dossier && (
          <VStack gap={4}>
            <DialogHeader
              title={`${dossier.project_name} — ${dossier.label}`}
              subtitle={`${dossier.bhk ? `${dossier.bhk}BHK` : 'Unit'} · ${dossier.level_label} · Entry: ${dossier.entry_facing} · Corner: ${dossier.is_corner_unit ? 'Yes' : 'No'}`}
              onOpenChange={setDossierOpen}
              hasDivider
              endContent={<Badge label={dossier.qa_status} variant={dossier.qa_status === 'PASS' ? 'success' : dossier.qa_status === 'WARN' ? 'warning' : 'error'} />}
            />

            <div className="kpi-strip">
              <div className="kpi-item">
                <Text type="supporting" color="secondary">Carpet Area</Text>
                <Heading level={4}>{Math.round(dossier.unit_carpet_sqft).toLocaleString()} sq ft</Heading>
                <Text type="supporting" color="secondary">{dossier.unit_carpet_sqm} m² (net {dossier.net_room_area_sqm} m²)</Text>
              </div>
              <div className="kpi-item">
                <Text type="supporting" color="secondary">Loading %</Text>
                <Heading level={4}>{dossier.loading_pct != null ? `${dossier.loading_pct}%` : '—'}</Heading>
                <Text type="supporting" color="secondary">BUA {dossier.bua_est_sqm} · SBUA {dossier.sbua_est_sqm} m²</Text>
              </div>
              <div className="kpi-item">
                <Text type="supporting" color="secondary">RERA Delta</Text>
                <Heading level={4}>{dossier.rera_delta_pct != null ? `${dossier.rera_delta_pct}%` : '—'}</Heading>
                <Text type="supporting" color="secondary">Declared {dossier.declared_rera_carpet_sqm ?? '—'} m²</Text>
              </div>
            </div>

            <Table<RoomDetail>
              data={dossier.rooms}
              columns={roomColumns}
              idKey="room_id"
              density="compact"
            />

            <VStack gap={2}>
              <Heading level={4}>Room Connectivity (Mermaid Topology)</Heading>
              <CodeBlock
                title="topology.mmd"
                language="text"
                width="100%"
                code={dossier.topology_mermaid}
              />
            </VStack>
          </VStack>
        )}
      </Dialog>
    </VStack>
  )
}
