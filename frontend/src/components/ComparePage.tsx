import { useEffect, useState } from 'react'
import { Badge } from '@astryxdesign/core/Badge'
import { Card } from '@astryxdesign/core/Card'
import { Divider } from '@astryxdesign/core/Divider'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Grid } from '@astryxdesign/core/Grid'
import { Heading } from '@astryxdesign/core/Heading'
import { HStack } from '@astryxdesign/core/HStack'
import { Selector } from '@astryxdesign/core/Selector'
import { Text } from '@astryxdesign/core/Text'
import { VStack } from '@astryxdesign/core/VStack'
import { api, type CompareProjectItem, type ProjectSummary } from '../api'

interface ComparePageProps {
  projects: ProjectSummary[]
  cacheKey: number
  onZoomImage: (src: string, title: string) => void
  onError: (msg: string) => void
}

export function ComparePage({ projects, cacheKey, onZoomImage, onError }: ComparePageProps) {
  const [slotA, setSlotA] = useState('')
  const [slotB, setSlotB] = useState('')
  const [slotC, setSlotC] = useState('')
  const [compared, setCompared] = useState<CompareProjectItem[]>([])

  useEffect(() => {
    if (projects.length > 0 && !slotA && !slotB) {
      setSlotA(projects[0]?.project_id ?? '')
      setSlotB(projects[1]?.project_id ?? '')
      setSlotC(projects[2]?.project_id ?? '')
    }
  }, [projects, slotA, slotB])

  useEffect(() => {
    const ids = [slotA, slotB, slotC].filter(Boolean)
    if (ids.length === 0) {
      setCompared([])
      return
    }
    api
      .compareProjects(ids)
      .then((res) => setCompared(res.projects))
      .catch((e) => onError(e instanceof Error ? e.message : 'Compare failed'))
  }, [slotA, slotB, slotC, onError])

  const options = [
    { value: '', label: '— None —' },
    ...projects.map((p) => ({ value: p.project_id, label: `${p.name}${p.city ? ` (${p.city})` : ''}` })),
  ]

  return (
    <VStack gap={5}>
      <VStack gap={0.5}>
        <Heading level={3}>Side-by-Side Floor Plate Comparison</Heading>
        <Text type="supporting" color="secondary">
          Pick 2 or 3 projects to inspect their typical floor plans and area efficiency metrics side by side.
        </Text>
      </VStack>

      <Grid columns={{ minWidth: 220 }} gap={3}>
        <Selector label="Project A" options={options} value={slotA} onChange={(v) => setSlotA(v ?? '')} />
        <Selector label="Project B" options={options} value={slotB} onChange={(v) => setSlotB(v ?? '')} />
        <Selector label="Project C (optional)" options={options} value={slotC} onChange={(v) => setSlotC(v ?? '')} />
      </Grid>

      {compared.length === 0 ? (
        <Card padding={6}>
          <EmptyState title="Select projects to compare" description="Choose at least two projects above." isCompact />
        </Card>
      ) : (
        <Grid columns={{ minWidth: 310 }} gap={4}>
          {compared.map((p) => {
            const imgUrl = p.floor_id ? api.floorImageUrl(p.floor_id, cacheKey) : null
            return (
              <Card key={p.project_id} padding={4}>
                <VStack gap={3}>
                  {imgUrl && (
                    <img
                      src={imgUrl}
                      alt={`Floor plate for ${p.name}`}
                      className="plan-image-frame"
                      onClick={() => onZoomImage(imgUrl, `${p.name} — Typical Floor Plate`)}
                    />
                  )}
                  <HStack justify="between" align="start">
                    <VStack gap={0.5}>
                      <Heading level={4}>{p.name}</Heading>
                      <Text type="supporting" color="secondary">{p.level_label || 'Typical'}</Text>
                    </VStack>
                    {p.qa_status && (
                      <Badge
                        label={p.qa_status}
                        variant={p.qa_status === 'PASS' ? 'success' : p.qa_status === 'WARN' ? 'warning' : 'error'}
                      />
                    )}
                  </HStack>

                  <Divider />

                  <Grid columns={2} gap={2}>
                    <VStack gap={0.5}>
                      <Text type="supporting" color="secondary">Gross Area</Text>
                      <Text weight="semibold" hasTabularNumbers>{p.gross_area_sqm ?? '—'} m²</Text>
                    </VStack>
                    <VStack gap={0.5}>
                      <Text type="supporting" color="secondary">Floor Efficiency</Text>
                      <Text weight="semibold" hasTabularNumbers>{p.floor_efficiency_pct ?? '—'}%</Text>
                    </VStack>
                    <VStack gap={0.5}>
                      <Text type="supporting" color="secondary">Core Ratio</Text>
                      <Text weight="semibold" hasTabularNumbers>{p.core_ratio_pct ?? '—'}%</Text>
                    </VStack>
                    <VStack gap={0.5}>
                      <Text type="supporting" color="secondary">Corridor Ratio</Text>
                      <Text weight="semibold" hasTabularNumbers>{p.corridor_ratio_pct ?? '—'}%</Text>
                    </VStack>
                    <VStack gap={0.5}>
                      <Text type="supporting" color="secondary">Avg Loading</Text>
                      <Text weight="semibold" hasTabularNumbers>{p.avg_loading_pct ?? '—'}%</Text>
                    </VStack>
                    <VStack gap={0.5}>
                      <Text type="supporting" color="secondary">Units / Lift</Text>
                      <Text weight="semibold" hasTabularNumbers>{p.units_per_lift ?? '—'}</Text>
                    </VStack>
                  </Grid>
                </VStack>
              </Card>
            )
          })}
        </Grid>
      )}
    </VStack>
  )
}
