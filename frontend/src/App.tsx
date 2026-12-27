import { useCallback, useEffect, useState } from 'react'
import { AppShell } from '@astryxdesign/core/AppShell'
import { Banner } from '@astryxdesign/core/Banner'
import { Button } from '@astryxdesign/core/Button'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { HStack } from '@astryxdesign/core/HStack'
import {
  SideNav,
  SideNavHeading,
  SideNavItem,
  SideNavSection,
} from '@astryxdesign/core/SideNav'
import { Text } from '@astryxdesign/core/Text'
import { TopNav } from '@astryxdesign/core/TopNav'
import { VStack } from '@astryxdesign/core/VStack'
import {
  Columns2,
  Download,
  Home,
  Plug,
  RefreshCw,
  ShieldCheck,
  Table2,
  Upload,
} from 'lucide-react'
import { api, type McpConfigResponse, type OverviewResponse, type ProfileItem } from './api'
import { ComparePage } from './components/ComparePage'
import { IngestPage } from './components/IngestPage'
import { McpSetupPage } from './components/McpSetupPage'
import { OverviewPage } from './components/OverviewPage'
import { QaNotesPage } from './components/QaNotesPage'
import { UnitsPage } from './components/UnitsPage'

type PageId = 'overview' | 'mcp' | 'ingest' | 'units' | 'compare' | 'qa'

const PAGE_TITLES: Record<PageId, string> = {
  overview: 'Home & Portfolio',
  mcp: 'MCP Setup & Connect',
  ingest: 'Ingest & DXF Profiles',
  units: 'Units & Benchmarks',
  compare: 'Visual Compare',
  qa: 'QA Audit & Notes',
}

export default function App() {
  const [page, setPage] = useState<PageId>('overview')
  const [overview, setOverview] = useState<OverviewResponse | null>(null)
  const [mcpConfig, setMcpConfig] = useState<McpConfigResponse | null>(null)
  const [profiles, setProfiles] = useState<ProfileItem[]>([])
  const [cacheKey, setCacheKey] = useState(() => Date.now())
  const [refreshSignal, setRefreshSignal] = useState(0)
  const [isDemoLoading, setIsDemoLoading] = useState(false)
  const [notice, setNotice] = useState<{ status: 'success' | 'error'; message: string } | null>(null)
  const [zoomImg, setZoomImg] = useState<{ src: string; title: string } | null>(null)

  const refreshAll = useCallback(async () => {
    try {
      const [ov, cfg, profs] = await Promise.all([
        api.getOverview(),
        api.getMcpConfig(),
        api.getProfiles(),
      ])
      setOverview(ov)
      setMcpConfig(cfg)
      setProfiles(profs)
      setCacheKey(Date.now())
      setRefreshSignal((n) => n + 1)
    } catch (e) {
      setNotice({
        status: 'error',
        message: e instanceof Error ? e.message : 'Failed to connect to local estaite API',
      })
    }
  }, [])

  useEffect(() => {
    void refreshAll()
  }, [refreshAll])

  const notifySuccess = useCallback((message: string) => {
    setNotice({ status: 'success', message })
  }, [])

  const notifyError = useCallback((message: string) => {
    setNotice({ status: 'error', message })
  }, [])

  const handleLoadDemo = async () => {
    setIsDemoLoading(true)
    try {
      const res = await api.ingestDemo()
      await refreshAll()
      notifySuccess(`Compiled ${res.ingested_count} demo buildings (3 PreDCR DXF + 2 Real IFC4)`)
    } catch (e) {
      notifyError(e instanceof Error ? e.message : 'Failed to load demo corpus')
    } finally {
      setIsDemoLoading(false)
    }
  }

  const handlePortfolioChanged = async (msg: string) => {
    await refreshAll()
    notifySuccess(msg)
  }

  const handleProfilesChanged = async (msg: string) => {
    const profs = await api.getProfiles()
    setProfiles(profs)
    notifySuccess(msg)
  }

  const sideNav = (
    <SideNav
      collapsible
      header={
        <SideNavHeading
          heading="estaite"
          subheading="AI Real Estate Plugin"
          icon={
            <img
              src="/logo-mark.png"
              alt="estaite logo"
              width={24}
              height={24}
              style={{ display: 'block', objectFit: 'contain' }}
            />
          }
        />
      }
      footer={
        <VStack gap={0.5} paddingInline={2} paddingBlock={2}>
          <Text type="label" color="primary">Local Knowledge Base</Text>
          <Text type="supporting" color="secondary">
            {overview ? `${overview.projects_count} projects · ${overview.units_count} units` : 'Connecting…'}
          </Text>
        </VStack>
      }
    >
      <SideNavSection title="Platform">
        <SideNavItem
          label="Home & Portfolio"
          icon={<Home size={16} />}
          isSelected={page === 'overview'}
          onClick={() => setPage('overview')}
        />
        <SideNavItem
          label="MCP Setup"
          icon={<Plug size={16} />}
          isSelected={page === 'mcp'}
          onClick={() => setPage('mcp')}
        />
        <SideNavItem
          label="Ingest & Profiles"
          icon={<Upload size={16} />}
          isSelected={page === 'ingest'}
          onClick={() => setPage('ingest')}
        />
      </SideNavSection>

      <SideNavSection title="Explore">
        <SideNavItem
          label="Units & Benchmarks"
          icon={<Table2 size={16} />}
          isSelected={page === 'units'}
          onClick={() => setPage('units')}
        />
        <SideNavItem
          label="Visual Compare"
          icon={<Columns2 size={16} />}
          isSelected={page === 'compare'}
          onClick={() => setPage('compare')}
        />
        <SideNavItem
          label="QA Audit & Notes"
          icon={<ShieldCheck size={16} />}
          isSelected={page === 'qa'}
          onClick={() => setPage('qa')}
        />
      </SideNavSection>
    </SideNav>
  )

  const topNav = (
    <TopNav
      startContent={<Text weight="semibold">{PAGE_TITLES[page]}</Text>}
      endContent={
        <HStack gap={2} align="center">
          <Button
            label="Refresh"
            size="sm"
            variant="ghost"
            icon={<RefreshCw size={14} />}
            onClick={() => void refreshAll()}
          />
          <Button
            label="Export HTML"
            size="sm"
            variant="secondary"
            icon={<Download size={14} />}
            href="/api/report/export"
          />
        </HStack>
      }
    />
  )

  return (
    <AppShell sideNav={sideNav} topNav={topNav} variant="surface" contentPadding={6}>
      <VStack gap={5} maxWidth={1280} style={{ marginInline: 'auto', width: '100%' }}>
        {notice && (
          <Banner
            status={notice.status}
            title={notice.message}
            isDismissable
            dismissLabel="Dismiss notification"
            onDismiss={() => setNotice(null)}
          />
        )}

        {page === 'overview' && (
          <OverviewPage
            overview={overview}
            cacheKey={cacheKey}
            isDemoLoading={isDemoLoading}
            onLoadDemo={() => void handleLoadDemo()}
            onNavigate={setPage}
            onZoomImage={(src, title) => setZoomImg({ src, title })}
          />
        )}

        {page === 'mcp' && <McpSetupPage config={mcpConfig} onNotify={notifySuccess} />}

        {page === 'ingest' && (
          <IngestPage
            profiles={profiles}
            isDemoLoading={isDemoLoading}
            onLoadDemo={() => void handleLoadDemo()}
            onPortfolioChanged={handlePortfolioChanged}
            onProfilesChanged={handleProfilesChanged}
            onError={notifyError}
          />
        )}

        {page === 'units' && <UnitsPage refreshSignal={refreshSignal} onError={notifyError} />}

        {page === 'compare' && (
          <ComparePage
            projects={overview?.projects ?? []}
            cacheKey={cacheKey}
            onZoomImage={(src, title) => setZoomImg({ src, title })}
            onError={notifyError}
          />
        )}

        {page === 'qa' && (
          <QaNotesPage
            refreshSignal={refreshSignal}
            onPortfolioChanged={handlePortfolioChanged}
            onError={notifyError}
          />
        )}
      </VStack>

      <Dialog
        isOpen={Boolean(zoomImg)}
        onOpenChange={(open) => {
          if (!open) setZoomImg(null)
        }}
        width="min(92vw, 1140px)"
        maxHeight="90dvh"
        padding={5}
      >
        {zoomImg && (
          <VStack gap={3}>
            <DialogHeader
              title={zoomImg.title}
              onOpenChange={(open) => {
                if (!open) setZoomImg(null)
              }}
              hasDivider
            />
            <img src={zoomImg.src} alt={zoomImg.title} className="plan-image-full" />
          </VStack>
        )}
      </Dialog>
    </AppShell>
  )
}
