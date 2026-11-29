import { useState, type FormEvent } from "react";
import { X } from "lucide-react";

import type { CreateProjectPayload } from "../../types/domain";

interface CreateProjectModalProps {
  isOpen: boolean;
  isSubmitting: boolean;
  onClose: () => void;
  onCreateProject: (payload: CreateProjectPayload) => Promise<boolean>;
}

export function CreateProjectModal({
  isOpen,
  isSubmitting,
  onClose,
  onCreateProject,
}: CreateProjectModalProps) {
  const [projectName, setProjectName] = useState("");
  const [projectDescription, setProjectDescription] = useState("");
  const [languageCode, setLanguageCode] = useState("tr");
  const [validationError, setValidationError] = useState<string | null>(null);

  if (!isOpen) {
    return null;
  }

  async function handleFormSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const cleanedName = projectName.trim();
    if (cleanedName.length === 0) {
      setValidationError("Project name is required.");
      return;
    }
    setValidationError(null);
    const createdSuccessfully = await onCreateProject({
      name: cleanedName,
      description: projectDescription.trim().length > 0 ? projectDescription.trim() : null,
      language_code: languageCode.trim() || "tr",
    });
    if (createdSuccessfully) {
      setProjectName("");
      setProjectDescription("");
      setLanguageCode("tr");
      onClose();
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-xs">
      <div className="w-full max-w-lg rounded-xl border border-slate-800 bg-slate-900 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-6 py-4">
          <div>
            <h2 className="text-base font-semibold text-slate-100">Create Annotation Project</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Organize vocal recordings, lyrics, and alignment datasets under one workspace.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-slate-200"
            aria-label="Close modal"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleFormSubmit} className="space-y-4 px-6 py-5">
          {validationError !== null && (
            <div className="rounded-lg border border-rose-500/40 bg-rose-950/50 px-3.5 py-2.5 text-sm text-rose-200">
              {validationError}
            </div>
          )}

          <div>
            <label
              htmlFor="project-name-input"
              className="mb-1.5 block text-xs font-medium tracking-wide text-slate-300 uppercase"
            >
              Project Name
            </label>
            <input
              id="project-name-input"
              type="text"
              value={projectName}
              onChange={(event) => setProjectName(event.target.value)}
              placeholder="Turkish Folk Vocals — Session 01"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
              autoFocus
            />
          </div>

          <div>
            <label
              htmlFor="project-description-input"
              className="mb-1.5 block text-xs font-medium tracking-wide text-slate-300 uppercase"
            >
              Description
            </label>
            <textarea
              id="project-description-input"
              rows={3}
              value={projectDescription}
              onChange={(event) => setProjectDescription(event.target.value)}
              placeholder="Notes about singer, microphone setup, recording corpus, or alignment target."
              className="w-full resize-none rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="project-language-input"
              className="mb-1.5 block text-xs font-medium tracking-wide text-slate-300 uppercase"
            >
              Language Code
            </label>
            <input
              id="project-language-input"
              type="text"
              value={languageCode}
              onChange={(event) => setLanguageCode(event.target.value)}
              className="w-28 rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2 font-mono text-sm text-slate-100 focus:border-cyan-500 focus:outline-none"
            />
          </div>

          <div className="flex items-center justify-end gap-2.5 border-t border-slate-800 pt-4">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-slate-700 px-4 py-2 text-sm font-medium text-slate-300 transition hover:bg-slate-800"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              className="rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {isSubmitting ? "Creating..." : "Create Project"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
