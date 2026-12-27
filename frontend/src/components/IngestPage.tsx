import { useEffect, useState } from 'react'
import { Button } from '@astryxdesign/core/Button'
import { Card } from '@astryxdesign/core/Card'
import { Divider } from '@astryxdesign/core/Divider'
import { FileInput } from '@astryxdesign/core/FileInput'
import { Grid } from '@astryxdesign/core/Grid'
import { Heading } from '@astryxdesign/core/Heading'
import { HStack } from '@astryxdesign/core/HStack'
import { Selector } from '@astryxdesign/core/Selector'
import { Text } from '@astryxdesign/core/Text'
import { TextArea } from '@astryxdesign/core/TextArea'
import { TextInput } from '@astryxdesign/core/TextInput'
import { VStack } from '@astryxdesign/core/VStack'
import { FolderInput, Save, Sparkles, Upload } from 'lucide-react'
import { api, type ProfileItem } from '../api'

interface IngestPageProps {
  profiles: ProfileItem[]
  isDemoLoading: boolean
  onLoadDemo: () => void
  onPortfolioChanged: (msg: string) => Promise<void>
  onProfilesChanged: (msg: string) => Promise<void>
  onError: (msg: string) => void
}

const TYPOLOGY_OPTIONS = [
  { value: 'residential_highrise', label: 'Residential High-Rise' },
  { value: 'commercial', label: 'Commercial' },
  { value: 'plotted', label: 'Plotted / Villa' },
  { value: 'mixed_use', label: 'Mixed Use' },
]

export function IngestPage({
  profiles,
  isDemoLoading,
  onLoadDemo,
  onPortfolioChanged,
  onProfilesChanged,
  onError,
}: IngestPageProps) {
  // Upload form
  const [projectName, setProjectName] = useState('')
  const [city, setCity] = useState('')
  const [typology, setTypology] = useState('residential_highrise')
  const [uploadProfile, setUploadProfile] = useState('predcr_gujarat')
  const [northDeg, setNorthDeg] = useState('')
  const [notes, setNotes] = useState('')
  const [files, setFiles] = useState<File[]>([])
  const [uploading, setUploading] = useState(false)

  // Local folder ingest
  const [folderPath, setFolderPath] = useState('')
  const [folderProfile, setFolderProfile] = useState('predcr_gujarat')
  const [ingestingFolder, setIngestingFolder] = useState(false)

  // Profile editor
  const [selectedEditProfile, setSelectedEditProfile] = useState('')
  const [profileNameInput, setProfileNameInput] = useState('')
  const [profileYaml, setProfileYaml] = useState('')
  const [savingProfile, setSavingProfile] = useState(false)

  const profileOptions = profiles.map((p) => ({
    value: p.profile_name,
    label: p.profile_name,
    description: p.description,
  }))

  useEffect(() => {
    if (profiles.length > 0 && !selectedEditProfile) {
      const first = profiles[0]
      setSelectedEditProfile(first.profile_name)
      setProfileNameInput(first.profile_name)
      setProfileYaml(first.yaml_content)
    }
  }, [profiles, selectedEditProfile])

  const handleSelectEditProfile = (val: string | null) => {
    if (!val) return
    setSelectedEditProfile(val)
    const found = profiles.find((p) => p.profile_name === val)
    if (found) {
      setProfileNameInput(found.profile_name)
      setProfileYaml(found.yaml_content)
    }
  }

  const handleUploadSubmit = async () => {
    if (!projectName.trim() || files.length === 0) {
      onError('Please enter a project name and attach at least one .dxf or .ifc file.')
      return
    }
    setUploading(true)
    try {
      const fd = new FormData()
      fd.append('project_name', projectName.trim())
      fd.append('city', city.trim())
      fd.append('typology', typology)
      fd.append('dxf_profile', uploadProfile)
      fd.append('north_angle_deg', northDeg.trim())
      fd.append('notes', notes.trim())
      for (const f of files) fd.append('files', f)

      const res = await api.ingestUpload(fd)
      setProjectName('')
      setCity('')
      setNorthDeg('')
      setNotes('')
      setFiles([])
      await onPortfolioChanged(`Compiled "${res.name}" (QA: ${res.qa_status})`)
    } catch (e) {
      onError(e instanceof Error ? e.message : 'Upload failed')
    } finally {
      setUploading(false)
    }
  }

  const handleFolderIngest = async () => {
    if (!folderPath.trim()) {
      onError('Enter a local directory path on disk.')
      return
    }
    setIngestingFolder(true)
    try {
      const res = await api.ingestFolder(folderPath.trim(), folderProfile)
      await onPortfolioChanged(`Compiled ${res.ingested_count} project(s) from folder`)
    } catch (e) {
      onError(e instanceof Error ? e.message : 'Folder ingestion failed')
    } finally {
      setIngestingFolder(false)
    }
  }

  const handleSaveProfile = async () => {
    if (!profileNameInput.trim()) {
      onError('Enter a profile name.')
      return
    }
    setSavingProfile(true)
    try {
      await api.saveProfile(profileNameInput.trim(), profileYaml)
      await onProfilesChanged(`Saved DXF profile "${profileNameInput.trim()}"`)
    } catch (e) {
      onError(e instanceof Error ? e.message : 'Invalid YAML profile')
    } finally {
      setSavingProfile(false)
    }
  }

  return (
    <VStack gap={6}>
      <Grid columns={{ minWidth: 340 }} gap={5}>
        {/* Upload Drawing Card */}
        <Card padding={5}>
          <VStack gap={4}>
            <VStack gap={0.5}>
              <Heading level={3}>Upload Drawings</Heading>
              <Text type="supporting" color="secondary">
                Drop .dxf or .ifc files plus optional project.yaml or PDF/TXT notes to compile a new project.
              </Text>
            </VStack>

            <Grid columns={{ minWidth: 180 }} gap={3}>
              <TextInput
                label="Project Name"
                isRequired
                value={projectName}
                onChange={setProjectName}
                placeholder="e.g. Shanti Heights"
              />
              <TextInput
                label="City"
                isOptional
                value={city}
                onChange={setCity}
                placeholder="e.g. Ahmedabad"
              />
              <Selector
                label="Typology"
                options={TYPOLOGY_OPTIONS}
                value={typology}
                onChange={(v) => v && setTypology(v)}
              />
              <Selector
                label="DXF Layer Profile"
                options={profileOptions}
                value={uploadProfile}
                onChange={(v) => v && setUploadProfile(v)}
              />
            </Grid>

            <Grid columns={{ minWidth: 180 }} gap={3}>
              <TextInput
                label="North Angle Override (deg CW)"
                isOptional
                value={northDeg}
                onChange={setNorthDeg}
                placeholder="Auto-detect"
              />
              <TextInput
                label="Short Notes"
                isOptional
                value={notes}
                onChange={setNotes}
                placeholder="e.g. Twin Kone lifts, AAC blocks"
              />
            </Grid>

            <FileInput
              label="Drawing & Sidecar Files"
              description="Accepts .dxf, .ifc, project.yaml, .pdf, .txt, .md"
              mode="dropzone"
              isMultiple
              accept=".dxf,.ifc,.yaml,.yml,.pdf,.txt,.md"
              value={files}
              onChange={(val) => {
                if (!val) setFiles([])
                else if (Array.isArray(val)) setFiles(val)
                else setFiles([val])
              }}
            />

            <HStack justify="end">
              <Button
                label="Compile & Index Project"
                variant="primary"
                icon={<Upload size={15} />}
                isLoading={uploading}
                onClick={handleUploadSubmit}
              />
            </HStack>
          </VStack>
        </Card>

        {/* Local Folder Ingest + Demo */}
        <VStack gap={4}>
          <Card padding={5}>
            <VStack gap={4}>
              <VStack gap={0.5}>
                <Heading level={3}>Ingest Local Folder</Heading>
                <Text type="supporting" color="secondary">
                  Point directly at a folder containing one or dozens of historical project subfolders on your computer.
                </Text>
              </VStack>

              <TextInput
                label="Local Directory Path"
                value={folderPath}
                onChange={setFolderPath}
                placeholder="/Users/you/Projects/drawings_archive"
              />

              <Selector
                label="Default DXF Layer Profile"
                options={profileOptions}
                value={folderProfile}
                onChange={(v) => v && setFolderProfile(v)}
              />

              <HStack gap={2} wrap="wrap">
                <Button
                  label="Ingest Folder"
                  variant="primary"
                  icon={<FolderInput size={15} />}
                  isLoading={ingestingFolder}
                  onClick={handleFolderIngest}
                />
                <Button
                  label="Bootstrap 5-Project Demo"
                  variant="secondary"
                  icon={<Sparkles size={15} />}
                  isLoading={isDemoLoading}
                  onClick={onLoadDemo}
                />
              </HStack>
            </VStack>
          </Card>

          <Card padding={5} variant="muted">
            <VStack gap={2}>
              <Heading level={4}>What the Compiler Produces</Heading>
              <Text type="supporting" color="secondary">
                • <strong>building.json</strong> — canonical room/unit geometry &amp; metrics
              </Text>
              <Text type="supporting" color="secondary">
                • <strong>portfolio.sqlite</strong> — fast SQL + full-text notes search
              </Text>
              <Text type="supporting" color="secondary">
                • <strong>floor_*_qa.png</strong> — annotated floor plans for humans &amp; vision LLMs
              </Text>
              <Text type="supporting" color="secondary">
                • <strong>summary.md &amp; topology.mmd</strong> — concise dossier &amp; connectivity graph
              </Text>
            </VStack>
          </Card>
        </VStack>
      </Grid>

      <Divider />

      {/* DXF Layer Profile Editor */}
      <VStack gap={4}>
        <VStack gap={0.5}>
          <Heading level={3}>DXF Layer Profiles</Heading>
          <Text type="supporting" color="secondary">
            Map your studio’s AutoCAD layer names (PreDCR, AIA, or custom office conventions) to semantic roles without touching Python code.
          </Text>
        </VStack>

        <Grid columns={{ minWidth: 220 }} gap={3}>
          <Selector
            label="Load Existing Profile"
            options={profileOptions}
            value={selectedEditProfile}
            onChange={handleSelectEditProfile}
          />
          <TextInput
            label="Save As Profile Name"
            value={profileNameInput}
            onChange={setProfileNameInput}
            placeholder="e.g. predcr_gujarat"
          />
        </Grid>

        <TextArea
          label="YAML Layer Mapping"
          rows={14}
          hasSpellCheck={false}
          value={profileYaml}
          onChange={setProfileYaml}
          controlStyle={{ fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace', fontSize: 13 }}
        />

        <HStack justify="end">
          <Button
            label="Save Profile YAML"
            variant="primary"
            icon={<Save size={15} />}
            isLoading={savingProfile}
            onClick={handleSaveProfile}
          />
        </HStack>
      </VStack>
    </VStack>
  )
}
