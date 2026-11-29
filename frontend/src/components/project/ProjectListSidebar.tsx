import { useState } from "react";
import { AudioLines, FolderPlus, Layers, RefreshCw, Search } from "lucide-react";

import type { ProjectSummary } from "../../types/domain";
import { formatIsoTimestamp } from "./formatters";

interface ProjectListSidebarProps {
  projects: ProjectSummary[];
  selectedProjectId: number | null;
  isLoadingProjects: boolean;
  onSelectProject: (projectId: number) => void;
  onOpenCreateModal: () => void;
  onRefreshProjects: () => void;
}

export function ProjectListSidebar({
  projects,
  selectedProjectId,
  isLoadingProjects,
  onSelectProject,
  onOpenCreateModal,
  onRefreshProjects,
}: ProjectListSidebarProps) {
  const [searchQuery, setSearchQuery] = useState("");

  const normalizedQuery = searchQuery.trim().toLocaleLowerCase("tr-TR");
  const filteredProjects = projects.filter((project) => {
    if (normalizedQuery.length === 0) {
      return true;
    }
    const matchesName = project.name.toLocaleLowerCase("tr-TR").includes(normalizedQuery);
    const matchesDescription = (project.description ?? "")
      .toLocaleLowerCase("tr-TR")
      .includes(normalizedQuery);
    return matchesName || matchesDescription;
  });

  return (
    <aside className="flex h-full w-full flex-col border-b border-slate-800 bg-slate-900/60 lg:w-80 lg:shrink-0 lg:border-r lg:border-b-0">
      <div className="border-b border-slate-800 p-4">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-xs font-semibold tracking-wider text-slate-400 uppercase">
            Projects ({projects.length})
          </h2>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={onRefreshProjects}
              disabled={isLoadingProjects}
              className="rounded-lg border border-slate-700/80 p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-slate-200 disabled:opacity-50"
              aria-label="Refresh projects"
              title="Refresh projects"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${isLoadingProjects ? "animate-spin" : ""}`} />
            </button>
            <button
              type="button"
              onClick={onOpenCreateModal}
              className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-3 py-1.5 text-xs font-semibold text-slate-950 transition hover:bg-cyan-400"
            >
              <FolderPlus className="h-3.5 w-3.5" />
              New Project
            </button>
          </div>
        </div>

        <div className="relative mt-3">
          <Search className="pointer-events-none absolute top-1/2 left-3 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
          <input
            type="text"
            value={searchQuery}
            onChange={(event) => setSearchQuery(event.target.value)}
            placeholder="Filter projects..."
            className="w-full rounded-lg border border-slate-800 bg-slate-950/90 py-1.5 pr-3 pl-8 text-xs text-slate-200 placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
          />
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-2.5">
        {isLoadingProjects && projects.length === 0 ? (
          <div className="space-y-2 p-2">
            <div className="h-16 animate-pulse rounded-lg bg-slate-800/60" />
            <div className="h-16 animate-pulse rounded-lg bg-slate-800/40" />
          </div>
        ) : filteredProjects.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-800 px-4 py-8 text-center">
            <p className="text-sm font-medium text-slate-300">
              {projects.length === 0 ? "No projects yet" : "No matching projects"}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              {projects.length === 0
                ? "Create your first project to ingest Turkish vocal WAV files and lyrics."
                : "Try adjusting your filter query."}
            </p>
          </div>
        ) : (
          <ul className="space-y-1.5">
            {filteredProjects.map((project) => {
              const isSelected = project.id === selectedProjectId;
              return (
                <li key={project.id}>
                  <button
                    type="button"
                    onClick={() => onSelectProject(project.id)}
                    className={`w-full rounded-xl border px-3.5 py-3 text-left transition ${
                      isSelected
                        ? "border-cyan-500/60 bg-cyan-500/10 shadow-sm"
                        : "border-transparent bg-slate-900/40 hover:border-slate-800 hover:bg-slate-800/50"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <span
                        className={`truncate text-sm font-semibold ${
                          isSelected ? "text-cyan-200" : "text-slate-100"
                        }`}
                      >
                        {project.name}
                      </span>
                      <span className="shrink-0 rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] font-medium text-slate-300 uppercase">
                        {project.language_code}
                      </span>
                    </div>

                    {project.description !== null && project.description.length > 0 && (
                      <p className="mt-1 line-clamp-2 text-xs text-slate-400">
                        {project.description}
                      </p>
                    )}

                    <div className="mt-2.5 flex items-center justify-between text-[11px] text-slate-400">
                      <div className="flex items-center gap-3">
                        <span className="inline-flex items-center gap-1">
                          <AudioLines className="h-3 w-3 text-cyan-400" />
                          {project.vocal_recording_count}
                        </span>
                        <span className="inline-flex items-center gap-1">
                          <Layers className="h-3 w-3 text-amber-400" />
                          {project.audio_segment_count}
                        </span>
                      </div>
                      <span className="text-[10px] text-slate-500">
                        {formatIsoTimestamp(project.updated_at)}
                      </span>
                    </div>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </aside>
  );
}
