"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  CheckCircle2,
  Edit3,
  Lock,
  MessageSquarePlus,
  Plus,
  ShieldAlert,
  Sparkles,
  Trash2,
} from "lucide-react";
import {
  createWhatsAppTemplate,
  deleteWhatsAppTemplate,
  fetchWhatsAppTemplates,
  reorderWhatsAppTemplates,
  updateWhatsAppTemplate,
  WhatsAppTemplateItem,
} from "@/lib/api";

interface WhatsAppTemplateDesignerProps {
  staffRole: string;
  clinicName?: string;
}

const TRIGGER_EVENTS = [
  "APPOINTMENT_BOOKED",
  "CLAIM_FORWARDED_TO_INSURER",
  "CLAIM_PRE_AUTH_APPROVED",
  "CLAIM_SETTLED",
  "DOCS_MISSING_ALERT",
  "CLAIM_DOC_VERIFIED",
  "CLINICAL_ESCALATION",
  "POST_OP_FOLLOWUP",
  "DPDP_CONSENT_GATE",
  "MANUAL",
];

const SAMPLE_VARS = [
  "CLM-2026-8812",
  "Star Health Portal",
  "₹65,000",
  "Ananya Gupta",
];

export default function WhatsAppTemplateDesigner({
  staffRole,
  clinicName = "Clinic",
}: WhatsAppTemplateDesignerProps) {
  const [templates, setTemplates] = useState<WhatsAppTemplateItem[]>([]);
  const [canEdit, setCanEdit] = useState<boolean>(
    staffRole.toUpperCase() === "ADMIN"
  );
  const [loading, setLoading] = useState<boolean>(true);
  const [saving, setSaving] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [editingId, setEditingId] = useState<number | null>(null);
  const [showForm, setShowForm] = useState<boolean>(false);
  const [name, setName] = useState<string>("");
  const [category, setCategory] = useState<string>("UTILITY");
  const [language, setLanguage] = useState<string>("en");
  const [triggerEvent, setTriggerEvent] = useState<string>("CLAIM_FORWARDED_TO_INSURER");
  const [bodyText, setBodyText] = useState<string>(
    "Namaste! Your claim {{1}} has been forwarded to {{2}} for ₹{{3}} by {{4}}."
  );
  const [buttonsCsv, setButtonsCsv] = useState<string>(
    "Download Claim Dossier PDF, View My 7-Stage Status"
  );
  const [isActive, setIsActive] = useState<boolean>(true);

  const loadTemplates = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchWhatsAppTemplates();
      setTemplates(res.templates || []);
      setCanEdit(Boolean(res.can_edit));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load templates");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadTemplates();
  }, [loadTemplates]);

  const resetForm = () => {
    setEditingId(null);
    setName("");
    setCategory("UTILITY");
    setLanguage("en");
    setTriggerEvent("CLAIM_FORWARDED_TO_INSURER");
    setBodyText(
      "Namaste! Your claim {{1}} has been forwarded to {{2}} for ₹{{3}} by {{4}}."
    );
    setButtonsCsv("Download Claim Dossier PDF, View My 7-Stage Status");
    setIsActive(true);
  };

  const handleEditStart = (t: WhatsAppTemplateItem) => {
    setEditingId(t.id);
    setName(t.name);
    setCategory(t.category);
    setLanguage(t.language);
    setTriggerEvent(t.trigger_event);
    setBodyText(t.body_text);
    setButtonsCsv((t.buttons_json || []).join(", "));
    setIsActive(t.is_active);
    setShowForm(true);
    setError(null);
    setNotice(null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canEdit) return;
    setSaving(true);
    setError(null);
    setNotice(null);

    const buttons = buttonsCsv
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);

    try {
      if (editingId !== null) {
        await updateWhatsAppTemplate(editingId, {
          name,
          category,
          language,
          trigger_event: triggerEvent,
          body_text: bodyText,
          buttons_json: buttons,
          is_active: isActive,
        });
        setNotice(`Updated template "${name}" and synced to live WhatsApp flow.`);
      } else {
        await createWhatsAppTemplate({
          name,
          category,
          language,
          trigger_event: triggerEvent,
          body_text: bodyText,
          buttons_json: buttons,
          is_active: isActive,
        });
        setNotice(`Created new WhatsApp template "${name}".`);
      }
      setShowForm(false);
      resetForm();
      await loadTemplates();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaving(false);
    }
  };

  const handleMove = async (index: number, direction: -1 | 1) => {
    if (!canEdit) return;
    const target = index + direction;
    if (target < 0 || target >= templates.length) return;
    const copy = [...templates];
    const [item] = copy.splice(index, 1);
    copy.splice(target, 0, item);
    setTemplates(copy);
    try {
      const updated = await reorderWhatsAppTemplates(copy.map((t) => t.id));
      setTemplates(updated);
      setNotice("Updated WhatsApp template sequence order.");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Reorder failed");
      loadTemplates();
    }
  };

  const handleToggleActive = async (t: WhatsAppTemplateItem) => {
    if (!canEdit) return;
    try {
      await updateWhatsAppTemplate(t.id, { is_active: !t.is_active });
      await loadTemplates();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Toggle failed");
    }
  };

  const handleDelete = async (t: WhatsAppTemplateItem) => {
    if (!canEdit) return;
    try {
      await deleteWhatsAppTemplate(t.id);
      setNotice(`Deleted template "${t.name}".`);
      await loadTemplates();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Delete failed");
    }
  };

  const previewBody = SAMPLE_VARS.reduce(
    (acc, val, idx) => acc.replaceAll(`{{${idx + 1}}}`, val),
    bodyText
  );
  const previewButtons = buttonsCsv
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);

  return (
    <div className="space-y-4">
      {/* Header & Role Gate Banner */}
      <div className="flex flex-wrap items-center justify-between gap-2 bg-slate-50 border border-slate-200 rounded-xl p-3">
        <div>
          <div className="flex items-center gap-2">
            <MessageSquarePlus className="w-4 h-4 text-[#0F4C5C]" />
            <h3 className="text-sm font-bold text-slate-900">
              {clinicName} — WhatsApp Template Designer &amp; Sequence Builder
            </h3>
          </div>
          <p className="text-[11px] text-slate-600 mt-0.5">
            Design Meta-approved utility templates and control dispatch sequence priority per lifecycle trigger.
          </p>
        </div>

        {canEdit ? (
          <button
            type="button"
            onClick={() => {
              if (showForm && editingId === null) {
                setShowForm(false);
              } else {
                resetForm();
                setShowForm(true);
              }
            }}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#0F4C5C] hover:bg-[#0A3642] text-white text-xs font-semibold cursor-pointer shadow-2xs"
          >
            <Plus className="w-3.5 h-3.5" />
            New WhatsApp Template
          </button>
        ) : (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-amber-50 border border-amber-300 text-amber-900 text-[11px] font-semibold">
            <Lock className="w-3.5 h-3.5" />
            Read-Only (Hospital ADMIN Required)
          </span>
        )}
      </div>

      {!canEdit && (
        <div className="flex items-start gap-2.5 p-3 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900">
          <ShieldAlert className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
          <div>
            <strong>Role Restriction:</strong> Your current role is{" "}
            <code className="font-mono font-bold">{staffRole}</code>. Only Hospital{" "}
            <strong>ADMIN</strong> accounts (e.g. <code className="font-mono">admin@eye7.in</code>)
            can create, edit, delete, or reorder WhatsApp templates.
          </div>
        </div>
      )}

      {error && (
        <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-800">
          {error}
        </div>
      )}

      {notice && (
        <div className="p-2.5 rounded-lg bg-emerald-50 border border-emerald-200 text-xs text-emerald-800 flex items-center gap-1.5">
          <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
          {notice}
        </div>
      )}

      {/* Designer Form + Live WhatsApp Preview */}
      {showForm && canEdit && (
        <form
          onSubmit={handleSubmit}
          className="bg-slate-50 border border-slate-200 rounded-xl p-4 grid grid-cols-1 lg:grid-cols-12 gap-4"
        >
          <div className="lg:col-span-7 space-y-3 text-xs">
            <div className="font-bold text-slate-900 flex items-center justify-between">
              <span>
                {editingId !== null ? "Edit WhatsApp Template" : "Create New WhatsApp Template"}
              </span>
              <button
                type="button"
                onClick={() => {
                  setShowForm(false);
                  resetForm();
                }}
                className="text-[11px] text-slate-500 hover:text-slate-800 cursor-pointer"
              >
                Cancel
              </button>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Template Slug Name *
                </label>
                <input
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="claim_forwarded_custom"
                  className="w-full px-2.5 py-1.5 bg-white border border-slate-300 rounded-lg font-mono"
                />
              </div>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Lifecycle Trigger Event
                </label>
                <select
                  value={triggerEvent}
                  onChange={(e) => setTriggerEvent(e.target.value)}
                  className="w-full px-2.5 py-1.5 bg-white border border-slate-300 rounded-lg"
                >
                  {TRIGGER_EVENTS.map((ev) => (
                    <option key={ev} value={ev}>
                      {ev}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="grid grid-cols-3 gap-2.5">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Category</label>
                <select
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                  className="w-full px-2.5 py-1.5 bg-white border border-slate-300 rounded-lg"
                >
                  <option value="UTILITY">UTILITY</option>
                  <option value="MARKETING">MARKETING</option>
                  <option value="AUTHENTICATION">AUTHENTICATION</option>
                </select>
              </div>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Language</label>
                <select
                  value={language}
                  onChange={(e) => setLanguage(e.target.value)}
                  className="w-full px-2.5 py-1.5 bg-white border border-slate-300 rounded-lg"
                >
                  <option value="en">English (en)</option>
                  <option value="hi">Hindi / Hinglish (hi)</option>
                </select>
              </div>
              <div className="flex items-end pb-1">
                <label className="inline-flex items-center gap-1.5 cursor-pointer font-semibold text-slate-700">
                  <input
                    type="checkbox"
                    checked={isActive}
                    onChange={(e) => setIsActive(e.target.checked)}
                    className="accent-[#0F4C5C]"
                  />
                  Active in Sequence
                </label>
              </div>
            </div>

            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="font-semibold text-slate-700">
                  Message Body (supports Meta {"{{1}}"}..{"{{4}}"} vars)
                </label>
                <div className="flex gap-1">
                  {["{{1}}", "{{2}}", "{{3}}", "{{4}}"].map((tok) => (
                    <button
                      key={tok}
                      type="button"
                      onClick={() => setBodyText((prev) => `${prev} ${tok}`)}
                      className="px-1.5 py-0.5 rounded bg-teal-50 border border-teal-200 text-[#0F4C5C] font-mono text-[10px] cursor-pointer"
                    >
                      +{tok}
                    </button>
                  ))}
                </div>
              </div>
              <textarea
                required
                rows={4}
                value={bodyText}
                onChange={(e) => setBodyText(e.target.value)}
                className="w-full px-2.5 py-2 bg-white border border-slate-300 rounded-lg text-xs"
              />
            </div>

            <div>
              <label className="block font-semibold text-slate-700 mb-1">
                Quick-Reply CTA Buttons (comma separated)
              </label>
              <input
                value={buttonsCsv}
                onChange={(e) => setButtonsCsv(e.target.value)}
                placeholder="Download Claim Dossier PDF, View Status"
                className="w-full px-2.5 py-1.5 bg-white border border-slate-300 rounded-lg"
              />
            </div>

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={saving}
                className="px-4 py-2 rounded-lg bg-[#0F4C5C] hover:bg-[#0A3642] text-white font-semibold cursor-pointer disabled:opacity-50"
              >
                {saving
                  ? "Saving..."
                  : editingId !== null
                  ? "Update Template"
                  : "Save & Add to Sequence"}
              </button>
            </div>
          </div>

          {/* Live WhatsApp Preview */}
          <div className="lg:col-span-5 bg-[#EFEAE2] rounded-xl p-3 border border-slate-200 flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between text-[10px] font-bold uppercase tracking-wider text-[#0F4C5C] mb-2">
                <span className="inline-flex items-center gap-1">
                  <Sparkles className="w-3 h-3" />
                  Live WhatsApp Preview
                </span>
                <span>{category}</span>
              </div>
              <div className="bg-white rounded-xl rounded-tl-xs p-3 shadow-xs border border-slate-200/80 text-xs text-slate-800 whitespace-pre-wrap leading-relaxed">
                {previewBody}
              </div>
              {previewButtons.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {previewButtons.map((btn) => (
                    <span
                      key={btn}
                      className="px-2.5 py-1 rounded-full bg-white border border-teal-300 text-[#0F4C5C] text-[11px] font-semibold"
                    >
                      {btn}
                    </span>
                  ))}
                </div>
              )}
            </div>
            <div className="mt-3 text-[10px] text-slate-500">
              Preview substitutes sample tokens into {"{{1}}"}..{"{{4}}"}. Lowest sequence_order active template for{" "}
              <code className="font-mono">{triggerEvent}</code> is dispatched automatically.
            </div>
          </div>
        </form>
      )}

      {/* Sequence List */}
      {loading ? (
        <div className="p-6 text-center text-xs text-slate-500">
          Loading clinic WhatsApp templates...
        </div>
      ) : (
        <div className="space-y-2.5">
          {templates.map((t, idx) => (
            <div
              key={t.id}
              className={`p-3.5 rounded-xl border transition space-y-2 ${
                t.is_active
                  ? "bg-white border-slate-200 hover:border-slate-300"
                  : "bg-slate-50/70 border-slate-200 opacity-75"
              }`}
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="flex items-start gap-2.5">
                  <span className="px-2 py-1 rounded-lg bg-[#0F4C5C] text-white font-bold text-[11px] tabular-nums">
                    #{t.sequence_order}
                  </span>
                  <div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="font-mono font-bold text-xs text-slate-900">
                        {t.name}
                      </span>
                      <span className="px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-700 font-semibold text-[10px]">
                        {t.trigger_event}
                      </span>
                      <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 font-semibold text-[10px]">
                        {t.category} • {t.language.toUpperCase()}
                      </span>
                      <span
                        className={`px-1.5 py-0.5 rounded-full text-[10px] font-bold ${
                          t.is_active
                            ? "bg-emerald-100 text-emerald-800"
                            : "bg-slate-200 text-slate-600"
                        }`}
                      >
                        {t.is_active ? "ACTIVE" : "PAUSED"}
                      </span>
                    </div>
                    <p className="text-xs text-slate-700 mt-1.5 whitespace-pre-line">
                      {t.body_text}
                    </p>
                    {t.buttons_json && t.buttons_json.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 mt-2">
                        {t.buttons_json.map((btn) => (
                          <span
                            key={btn}
                            className="px-2 py-0.5 rounded-full bg-teal-50 text-[#0F4C5C] border border-teal-200 text-[10px] font-semibold"
                          >
                            CTA: {btn}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                </div>

                {canEdit && (
                  <div className="flex items-center gap-1 shrink-0">
                    <button
                      type="button"
                      disabled={idx === 0}
                      onClick={() => handleMove(idx, -1)}
                      title="Move Earlier in Sequence"
                      className="p-1.5 rounded-lg border border-slate-200 hover:bg-slate-100 disabled:opacity-30 cursor-pointer"
                    >
                      <ArrowUp className="w-3.5 h-3.5 text-slate-700" />
                    </button>
                    <button
                      type="button"
                      disabled={idx === templates.length - 1}
                      onClick={() => handleMove(idx, 1)}
                      title="Move Later in Sequence"
                      className="p-1.5 rounded-lg border border-slate-200 hover:bg-slate-100 disabled:opacity-30 cursor-pointer"
                    >
                      <ArrowDown className="w-3.5 h-3.5 text-slate-700" />
                    </button>
                    <button
                      type="button"
                      onClick={() => handleToggleActive(t)}
                      className="px-2 py-1 rounded-lg border border-slate-200 hover:bg-slate-100 text-[11px] font-semibold text-slate-700 cursor-pointer"
                    >
                      {t.is_active ? "Pause" : "Activate"}
                    </button>
                    <button
                      type="button"
                      onClick={() => handleEditStart(t)}
                      title="Edit Template"
                      className="p-1.5 rounded-lg border border-slate-200 hover:bg-teal-50 text-[#0F4C5C] cursor-pointer"
                    >
                      <Edit3 className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDelete(t)}
                      title="Delete Template"
                      className="p-1.5 rounded-lg border border-rose-200 hover:bg-rose-50 text-rose-600 cursor-pointer"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
