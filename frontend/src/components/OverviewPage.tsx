import { Badge } from '@astryxdesign/core/Badge'
import { Button } from '@astryxdesign/core/Button'
import { Card } from '@astryxdesign/core/Card'
import { Divider } from '@astryxdesign/core/Divider'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Grid } from '@astryxdesign/core/Grid'
import { Heading } from '@astryxdesign/core/Heading'
import { HStack } from '@astryxdesign/core/HStack'
import { Text } from '@astryxdesign/core/Text'
import { VStack } from '@astryxdesign/core/VStack'
import { Building2, Plug, Sparkles, Upload } from 'lucide-react'
import { api, type OverviewResponse } from '../api'

interface OverviewPageProps {
  overview: OverviewResponse | null
  cacheKey: number
  isDemoLoading: boolean
  onLoadDemo: () => void
  onNavigate: (page: 'overview' | 'mcp' | 'ingest' | 'units' | 'compare' | 'qa') => void
  onZoomImage: (src: string, title: string) => void
}

function qaBadgeVariant(status: string): 'success' | 'warning' | 'error' | 'neutral' {
  if (status === 'PASS') return 'success'
  if (status === 'WARN') return 'warning'
  if (status === 'FAIL') return 'error'
  return 'neutral'
}

export function OverviewPage({
  overview,
  cacheKey,
  isDemoLoading,
  onLoadDemo,
  onNavigate,
  onZoomImage,
}: OverviewPageProps) {
  const summary = overview?.portfolio_summary
  const projects = overview?.projects ?? []
  const qc = overview?.qa_counts ?? { PASS: 0, WARN: 0, FAIL: 0 }

  return (
    <VStack gap={6}>
      {/* Clean top summary strip */}
      <div className="kpi-strip">
        <div className="kpi-item">
          <Text type="supporting" color="secondary">Indexed Projects</Text>
          <Heading level={2}>{overview?.projects_count ?? 0}</Heading>
          <Text type="supporting" color="secondary">
            {qc.PASS} pass · {qc.WARN} warn · {qc.FAIL} fail
          </Text>
        </div>

        <div className="kpi-item">
          <Text type="supporting" color="secondary">Indexed Units</Text>
          <Heading level={2}>{overview?.units_count ?? 0}</Heading>
          <Text type="supporting" color="secondary">
            Median loading {summary?.loading_pct.median != null ? `${summary.loading_pct.median}%` : '—'}
          </Text>
        </div>

        <div className="kpi-item">
          <Text type="supporting" color="secondary">Median Efficiency</Text>
          <Heading level={2}>
            {summary?.floor_efficiency_pct.median != null ? `${summary.floor_efficiency_pct.median}%` : '—'}
          </Heading>
          <Text type="supporting" color="secondary">
            {summary?.floor_efficiency_pct.min != null
              ? `Range ${summary.floor_efficiency_pct.min}%–${summary.floor_efficiency_pct.max}%`
              : 'Across typical plates'}
          </Text>
        </div>

        <div className="kpi-item">
          <Text type="supporting" color="secondary">Core / Corridor</Text>
          <Heading level={2}>
            {summary?.core_ratio_pct.median != null ? `${summary.core_ratio_pct.median}%` : '—'}
            {' / '}
            {summary?.corridor_ratio_pct.median != null ? `${summary.corridor_ratio_pct.median}%` : '—'}
          </Heading>
          <Text type="supporting" color="secondary">
            {summary?.typical_floorplates ?? 0} typical floor plates
          </Text>
        </div>
      </div>

      {/* Quick actions row */}
      <HStack gap={3} wrap="wrap" align="center" justify="between">
        <VStack gap={0.5}>
          <Heading level={3}>Portfolio Drawings</Heading>
          <Text type="supporting" color="secondary">
            Verified local spatial database — click any floor plate to inspect at full resolution.
          </Text>
        </VStack>
        <HStack gap={2} wrap="wrap">
          <Button
            label={isDemoLoading ? 'Loading demo…' : 'Load 5-Project Demo'}
            variant="secondary"
            size="sm"
            icon={<Sparkles size={15} />}
            isLoading={isDemoLoading}
            onClick={onLoadDemo}
          />
          <Button
            label="Add Drawings"
            variant="secondary"
            size="sm"
            icon={<Upload size={15} />}
            onClick={() => onNavigate('ingest')}
          />
          <Button
            label="Connect MCP"
            variant="primary"
            size="sm"
            icon={<Plug size={15} />}
            onClick={() => onNavigate('mcp')}
          />
        </HStack>
      </HStack>

      {projects.length === 0 ? (
        <Card padding={6}>
          <EmptyState
            title="No buildings compiled yet"
            description="Bootstrap the built-in 5-project demo (3 PreDCR residential DXF towers + 2 real ArchiCAD IFC4 buildings) or upload your own .dxf and .ifc files."
            icon={<Building2 size={32} />}
            actions={
              <HStack gap={2}>
                <Button
                  label="Load Demo Corpus"
                  variant="primary"
                  isLoading={isDemoLoading}
                  onClick={onLoadDemo}
                />
                <Button label="Upload Drawings" variant="secondary" onClick={() => onNavigate('ingest')} />
              </HStack>
            }
          />
        </Card>
      ) : (
        <Grid columns={{ minWidth: 310 }} gap={4}>
          {projects.map((p) => {
            const imgUrl = p.typical_floor_id ? api.floorImageUrl(p.typical_floor_id, cacheKey) : null
            const mix = Object.entries(p.unit_mix || {})
              .map(([k, v]) => `${v}× ${k}`)
              .join(', ')

            return (
              <Card key={p.project_id} padding={4}>
                <VStack gap={3}>
                  {imgUrl ? (
                    <img
                      src={imgUrl}
                      alt={`Floor plate QA render for ${p.name}`}
                      className="plan-image-frame"
                      onClick={() => onZoomImage(imgUrl, `${p.name} — Annotated Floor Plate`)}
                    />
                  ) : (
                    <div
                      className="plan-image-frame"
                      style={{ display: 'grid', placeItems: 'center', color: '#6b7280', cursor: 'default' }}
                    >
                      No QA floor plan
                    </div>
                  )}

                  <HStack justify="between" align="start" gap={2}>
                    <VStack gap={0.5}>
                      <Heading level={4}>{p.name}</Heading>
                      <Text type="supporting" color="secondary">
                        {[p.city, p.year, mix].filter(Boolean).join(' · ') || '—'}
                      </Text>
                    </VStack>
                    <Badge label={p.qa_status} variant={qaBadgeVariant(p.qa_status)} />
                  </HStack>

                  <Divider />

                  <HStack justify="between" gap={2}>
                    <VStack gap={0.5}>
                      <Text type="supporting" color="secondary">Efficiency</Text>
                      <Text weight="semibold" hasTabularNumbers>
                        {p.typical_efficiency_pct != null ? `${p.typical_efficiency_pct}%` : '—'}
                      </Text>
                    </VStack>
                    <VStack gap={0.5}>
                      <Text type="supporting" color="secondary">Core Ratio</Text>
                      <Text weight="semibold" hasTabularNumbers>
                        {p.typical_core_ratio_pct != null ? `${p.typical_core_ratio_pct}%` : '—'}
                      </Text>
                    </VStack>
                    <VStack gap={0.5}>
                      <Text type="supporting" color="secondary">Units / Lift</Text>
                      <Text weight="semibold" hasTabularNumbers>
                        {p.typical_units_per_lift != null ? String(p.typical_units_per_lift) : '—'}
                      </Text>
                    </VStack>
                  </HStack>
                </VStack>
              </Card>
            )
          })}
        </Grid>
      )}
    </VStack>
  )
}
