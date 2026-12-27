import { useCallback, useEffect, useState } from 'react'
import { Badge } from '@astryxdesign/core/Badge'
import { Button } from '@astryxdesign/core/Button'
import { Card } from '@astryxdesign/core/Card'
import { Code } from '@astryxdesign/core/Code'
import { Divider } from '@astryxdesign/core/Divider'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Heading } from '@astryxdesign/core/Heading'
import { HStack } from '@astryxdesign/core/HStack'
import { Text } from '@astryxdesign/core/Text'
import { TextInput } from '@astryxdesign/core/TextInput'
import { VStack } from '@astryxdesign/core/VStack'
import { Search, Trash2 } from 'lucide-react'
import { api, type NoteHit, type QaAuditItem } from '../api'

interface QaNotesPageProps {
  refreshSignal: number
  onPortfolioChanged: (msg: string) => Promise<void>
  onError: (msg: string) => void
}

export function QaNotesPage({ refreshSignal, onPortfolioChanged, onError }: QaNotesPageProps) {
  const [query, setQuery] = useState('')
  const [hits, setHits] = useState<NoteHit[]>([])
  const [searched, setSearched] = useState(false)
  const [audit, setAudit] = useState<QaAuditItem[]>([])

  const loadAudit = useCallback(async () => {
    try {
      const items = await api.getQaAudit()
      setAudit(items)
    } catch (e) {
      onError(e instanceof Error ? e.message : 'Failed to load QA audit')
    }
  }, [onError])

  useEffect(() => {
    void loadAudit()
  }, [loadAudit, refreshSignal])

  const runSearch = async () => {
    if (!query.trim()) {
      setHits([])
      setSearched(false)
      return
    }
    try {
      const res = await api.searchNotes(query.trim())
      setHits(res)
      setSearched(true)
    } catch (e) {
      onError(e instanceof Error ? e.message : 'Notes search failed')
    }
  }

  const handleDelete = async (pid: string, name: string) => {
    try {
      await api.deleteProject(pid)
      await onPortfolioChanged(`Removed "${name}" from portfolio`)
    } catch (e) {
      onError(e instanceof Error ? e.message : 'Could not remove project')
    }
  }

  return (
    <VStack gap={6}>
      {/* Full-Text Sidecar Search */}
      <VStack gap={3}>
        <VStack gap={0.5}>
          <Heading level={3}>Search Project Notes &amp; Specs</Heading>
          <Text type="supporting" color="secondary">
            Full-text search across project.yaml notes, RERA schedules, and attached PDF/TXT documents.
          </Text>
        </VStack>

        <HStack gap={2} align="end" wrap="wrap">
          <TextInput
            label="Search notes"
            isLabelHidden
            width={360}
            startIcon={<Search size={15} />}
            value={query}
            onChange={setQuery}
            onEnter={() => void runSearch()}
            placeholder="Search e.g. Kone, AAC, basement, RERA, marble…"
          />
          <Button label="Search" variant="primary" onClick={() => void runSearch()} />
        </HStack>

        {searched && hits.length === 0 && (
          <Text type="supporting" color="secondary">No matching excerpts found for “{query}”.</Text>
        )}

        {hits.length > 0 && (
          <VStack gap={2}>
            {hits.map((h, i) => (
              <Card key={`${h.project_id}-${i}`} padding={4}>
                <VStack gap={1}>
                  <HStack gap={2} align="center">
                    <Text weight="semibold">{h.project_name}</Text>
                    <Text type="supporting" color="secondary">
                      {h.source_file} · {h.section}
                    </Text>
                  </HStack>
                  <Text type="body">{h.snippet}</Text>
                </VStack>
              </Card>
            ))}
          </VStack>
        )}
      </VStack>

      <Divider />

      {/* QA Audit */}
      <VStack gap={3}>
        <VStack gap={0.5}>
          <Heading level={3}>QA Audit &amp; RERA Verification</Heading>
          <Text type="supporting" color="secondary">
            Review geometry warnings, declared vs. extracted RERA carpet deltas, or remove projects from the local library.
          </Text>
        </VStack>

        {audit.length === 0 ? (
          <Card padding={6}>
            <EmptyState title="No compiled projects" description="Ingest drawings to run QA checks." isCompact />
          </Card>
        ) : (
          <VStack gap={3}>
            {audit.map((item) => (
              <Card key={item.project_id} padding={4}>
                <VStack gap={3}>
                  <HStack justify="between" align="center" wrap="wrap" gap={2}>
                    <HStack gap={2} align="center">
                      <Heading level={4}>{item.name}</Heading>
                      <Code>{item.project_id}</Code>
                      <Badge
                        label={item.qa_status}
                        variant={item.qa_status === 'PASS' ? 'success' : item.qa_status === 'WARN' ? 'warning' : 'error'}
                      />
                    </HStack>
                    <Button
                      label="Remove"
                      size="sm"
                      variant="ghost"
                      icon={<Trash2 size={14} />}
                      onClick={() => void handleDelete(item.project_id, item.name)}
                    />
                  </HStack>

                  {item.warnings.length === 0 ? (
                    <Text type="supporting" color="secondary">
                      Zero warnings — all polygons, room labels, and RERA checks verified cleanly.
                    </Text>
                  ) : (
                    <VStack gap={1.5}>
                      {item.warnings.map((w, idx) => (
                        <HStack key={idx} gap={2} align="start">
                          <Badge label={w.code} variant={w.severity === 'FAIL' ? 'error' : 'warning'} />
                          <Text type="supporting">{w.message}</Text>
                        </HStack>
                      ))}
                    </VStack>
                  )}
                </VStack>
              </Card>
            ))}
          </VStack>
        )}
      </VStack>
    </VStack>
  )
}
