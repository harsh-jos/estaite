import { useState } from 'react'
import { Button } from '@astryxdesign/core/Button'
import { Card } from '@astryxdesign/core/Card'
import { Code } from '@astryxdesign/core/Code'
import { CodeBlock } from '@astryxdesign/core/CodeBlock'
import { Divider } from '@astryxdesign/core/Divider'
import { Grid } from '@astryxdesign/core/Grid'
import { Heading } from '@astryxdesign/core/Heading'
import { HStack } from '@astryxdesign/core/HStack'
import { Tab, TabList } from '@astryxdesign/core/TabList'
import { Text } from '@astryxdesign/core/Text'
import { VStack } from '@astryxdesign/core/VStack'
import { Copy } from 'lucide-react'
import type { McpConfigResponse } from '../api'

interface McpSetupPageProps {
  config: McpConfigResponse | null
  onNotify: (msg: string) => void
}

const SAMPLE_PROMPTS = [
  'Across our indexed portfolio, which 3BHK layouts between 1,200 and 1,500 sq ft achieve the lowest loading % and highest floor efficiency?',
  'Compare Ambli Residency, Bopal Heights, and SG Highway Sky Residences side by side — show core ratio, corridor waste, units per lift, and inspect their floor visuals.',
  'Find all residential units with zero West-facing bedrooms, show their room-by-room dossier, and highlight any QA warnings.',
  'Search our project notes for lift brands, AAC blocks, or basement parking lessons learned.',
]

export function McpSetupPage({ config, onNotify }: McpSetupPageProps) {
  const [clientTab, setClientTab] = useState('claude')

  const copyText = async (text: string, label: string) => {
    await navigator.clipboard.writeText(text)
    onNotify(`Copied ${label} to clipboard`)
  }

  return (
    <VStack gap={6}>
      <VStack gap={1}>
        <Heading level={3}>Connect Your AI Client via MCP</Heading>
        <Text type="supporting" color="secondary">
          Daily portfolio queries happen right inside Claude Desktop, Cursor, or Claude Code. Everything runs locally against your compiled SQLite database—nothing is uploaded to the cloud.
        </Text>
      </VStack>

      <VStack gap={4}>
        <TabList value={clientTab} onChange={setClientTab} hasDivider>
          <Tab value="claude" label="Claude Desktop" />
          <Tab value="cursor" label="Cursor" />
          <Tab value="cli" label="Claude Code CLI" />
          <Tab value="http" label="Streamable HTTP" />
        </TabList>

        {clientTab === 'claude' && (
          <VStack gap={2}>
            <Text type="supporting" color="secondary">
              Paste into <Code>~/Library/Application Support/Claude/claude_desktop_config.json</Code> and restart Claude Desktop:
            </Text>
            <CodeBlock
              title="claude_desktop_config.json"
              language="json"
              width="100%"
              code={config?.claude_desktop_json ?? '// Loading…'}
              onCopy={() => onNotify('Copied Claude Desktop config')}
            />
          </VStack>
        )}

        {clientTab === 'cursor' && (
          <VStack gap={2}>
            <Text type="supporting" color="secondary">
              Paste into <Code>.cursor/mcp.json</Code> in your workspace or global Cursor MCP settings:
            </Text>
            <CodeBlock
              title=".cursor/mcp.json"
              language="json"
              width="100%"
              code={config?.cursor_json ?? '// Loading…'}
              onCopy={() => onNotify('Copied Cursor MCP config')}
            />
          </VStack>
        )}

        {clientTab === 'cli' && (
          <VStack gap={2}>
            <Text type="supporting" color="secondary">
              Run once in your terminal to register the local stdio MCP server:
            </Text>
            <CodeBlock
              title="Terminal"
              language="bash"
              width="100%"
              code={config?.claude_code_cmd ?? '# Loading…'}
              onCopy={() => onNotify('Copied Claude Code command')}
            />
          </VStack>
        )}

        {clientTab === 'http' && (
          <VStack gap={2}>
            <Text type="supporting" color="secondary">
              Start Streamable HTTP transport for web or remote MCP clients (endpoint: <Code>{config?.http_url ?? ''}</Code>):
            </Text>
            <CodeBlock
              title="Terminal"
              language="bash"
              width="100%"
              code={config?.http_serve_cmd ?? '# Loading…'}
              onCopy={() => onNotify('Copied HTTP serve command')}
            />
          </VStack>
        )}
      </VStack>

      <Divider />

      <Grid columns={{ minWidth: 320 }} gap={6}>
        <VStack gap={4}>
          <VStack gap={3}>
            <VStack gap={0.5}>
              <Heading level={4}>5 Generalized Deterministic Tools</Heading>
              <Text type="supporting" color="secondary">
                Composable SQL, sandboxed Shapely geometry, unit dossiers, and floor visuals—zero raw coordinates in LLM context.
              </Text>
            </VStack>

            <VStack gap={2}>
              {(config?.tools ?? []).map((t) => (
                <VStack key={t.name} gap={0.5} style={{ paddingBottom: 10, borderBottom: '1px solid #eceef2' }}>
                  <Code>{t.name}</Code>
                  <Text type="supporting" color="secondary">{t.purpose}</Text>
                </VStack>
              ))}
            </VStack>
          </VStack>

          {(config?.playbooks?.length ?? 0) > 0 && (
            <VStack gap={3}>
              <VStack gap={0.5}>
                <Heading level={4}>4 Built-In Playbooks (MCP Prompts)</Heading>
                <Text type="supporting" color="secondary">
                  Step-by-step verification recipes bundled with the MCP server and the <Code>plugin/</Code> package.
                </Text>
              </VStack>

              <VStack gap={2}>
                {(config?.playbooks ?? []).map((pb) => (
                  <VStack key={pb.name} gap={0.5} style={{ paddingBottom: 10, borderBottom: '1px solid #eceef2' }}>
                    <Code>{pb.name}</Code>
                    <Text type="supporting" color="secondary">{pb.purpose}</Text>
                  </VStack>
                ))}
              </VStack>
            </VStack>
          )}
        </VStack>

        <VStack gap={3}>
          <VStack gap={0.5}>
            <Heading level={4}>Prompts to Try After Connecting</Heading>
            <Text type="supporting" color="secondary">
              Copy any question into Claude or Cursor once MCP is connected.
            </Text>
          </VStack>

          <VStack gap={3}>
            {SAMPLE_PROMPTS.map((prompt, idx) => (
              <Card key={idx} padding={4}>
                <VStack gap={3}>
                  <Text type="body">“{prompt}”</Text>
                  <HStack justify="end">
                    <Button
                      label="Copy prompt"
                      size="sm"
                      variant="ghost"
                      icon={<Copy size={14} />}
                      onClick={() => copyText(prompt, 'prompt')}
                    />
                  </HStack>
                </VStack>
              </Card>
            ))}
          </VStack>
        </VStack>
      </Grid>
    </VStack>
  )
}
