/**
 * Shared Edit & Permanent Delete modals for Teacher Student Management.
 */

import { apiRequest } from "./api.js";
import { escapeHtml, hideAlert, showAlert } from "./ui.js";

export function mountStudentModals({ onChanged }) {
  const host = document.createElement("div");
  host.innerHTML = `
    <div id="stu-edit-modal" class="t-modal-backdrop hidden" role="dialog" aria-modal="true" aria-labelledby="stu-edit-title">
      <div class="t-modal">
        <div class="t-modal-head">
          <h3 id="stu-edit-title">Edit Student</h3>
          <button type="button" class="t-modal-close" data-close-edit aria-label="Close">&times;</button>
        </div>
        <div id="stu-edit-alert" class="alert hidden" role="status"></div>
        <form id="stu-edit-form">
          <input type="hidden" id="edit-stu-id" />
          <div class="form-group">
            <label class="form-label" for="edit-stu-name">Student Name *</label>
            <input class="form-control" id="edit-stu-name" type="text" required />
          </div>
          <div class="form-group">
            <label class="form-label" for="edit-stu-regno">Register Number *</label>
            <input class="form-control" id="edit-stu-regno" type="text" required />
          </div>
          <div class="t-modal-actions">
            <button type="button" class="btn btn-secondary" data-close-edit>Cancel</button>
            <button type="submit" id="save-edit-stu-btn" class="btn btn-navy">Save Changes</button>
          </div>
        </form>
      </div>
    </div>

    <div id="stu-delete-modal" class="t-modal-backdrop hidden" role="dialog" aria-modal="true" aria-labelledby="stu-del-title">
      <div class="t-modal">
        <div class="t-modal-head">
          <h3 id="stu-del-title" style="color:#b91c1c;">Permanently Delete Student</h3>
          <button type="button" class="t-modal-close" data-close-del aria-label="Close">&times;</button>
        </div>
        <div id="stu-del-alert" class="alert hidden" role="status"></div>
        <p id="stu-del-summary" style="margin:0 0 0.75rem;line-height:1.5;"></p>
        <div id="stu-del-impact" class="t-impact-box">Checking related academic records…</div>
        <div class="t-modal-actions">
          <button type="button" class="btn btn-secondary" data-close-del>Cancel</button>
          <button type="button" id="confirm-del-stu-btn" class="btn btn-danger">Permanently Delete</button>
        </div>
      </div>
    </div>
  `;
  document.body.appendChild(host);

  const editModal = document.getElementById("stu-edit-modal");
  const editAlert = document.getElementById("stu-edit-alert");
  const editForm = document.getElementById("stu-edit-form");
  const saveEditBtn = document.getElementById("save-edit-stu-btn");

  const delModal = document.getElementById("stu-delete-modal");
  const delAlert = document.getElementById("stu-del-alert");
  const delSummary = document.getElementById("stu-del-summary");
  const delImpact = document.getElementById("stu-del-impact");
  const confirmDelBtn = document.getElementById("confirm-del-stu-btn");
  let deletingStudentId = null;

  function closeEdit() {
    editModal.classList.add("hidden");
  }
  function closeDel() {
    delModal.classList.add("hidden");
    deletingStudentId = null;
  }

  host.querySelectorAll("[data-close-edit]").forEach((el) => el.addEventListener("click", closeEdit));
  host.querySelectorAll("[data-close-del]").forEach((el) => el.addEventListener("click", closeDel));

  editForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    hideAlert(editAlert);
    const id = document.getElementById("edit-stu-id").value;
    const fullName = document.getElementById("edit-stu-name").value.trim();
    const regNo = document.getElementById("edit-stu-regno").value.trim();
    if (!fullName || !regNo) {
      showAlert(editAlert, "Student Name and Register Number are required.", "error");
      return;
    }

    saveEditBtn.disabled = true;
    saveEditBtn.textContent = "Saving…";
    try {
      const res = await apiRequest(`/students/${encodeURIComponent(id)}/`, {
        method: "PATCH",
        body: JSON.stringify({ full_name: fullName, register_number: regNo }),
      });
      closeEdit();
      if (onChanged) await onChanged(res.message || "Student updated successfully.");
    } catch (err) {
      const detail =
        err.payload?.errors?.register_number?.[0] ||
        err.payload?.errors?.non_field_errors?.[0] ||
        err.message ||
        "Failed to update student.";
      showAlert(editAlert, detail, "error");
    } finally {
      saveEditBtn.disabled = false;
      saveEditBtn.textContent = "Save Changes";
    }
  });

  confirmDelBtn.addEventListener("click", async () => {
    if (!deletingStudentId) return;
    hideAlert(delAlert);
    confirmDelBtn.disabled = true;
    confirmDelBtn.textContent = "Deleting…";
    try {
      const res = await apiRequest(`/students/${encodeURIComponent(deletingStudentId)}/`, {
        method: "DELETE",
      });
      closeDel();
      if (onChanged) await onChanged(res.message || "Student permanently deleted.");
    } catch (err) {
      showAlert(delAlert, err.message || "Failed to delete student.", "error");
    } finally {
      confirmDelBtn.disabled = false;
      confirmDelBtn.textContent = "Permanently Delete";
    }
  });

  return {
    openEditModal(student) {
      hideAlert(editAlert);
      document.getElementById("edit-stu-id").value = student.id;
      document.getElementById("edit-stu-name").value = student.full_name || "";
      document.getElementById("edit-stu-regno").value = student.register_number || "";
      editModal.classList.remove("hidden");
      document.getElementById("edit-stu-name").focus();
    },

    async openDeleteModal(student) {
      hideAlert(delAlert);
      deletingStudentId = student.id;
      delSummary.innerHTML = `Are you sure you want to permanently delete <strong>${escapeHtml(student.full_name)}</strong> (Register No: <code>${escapeHtml(student.register_number)}</code>)?`;
      delImpact.textContent = "Checking related academic records…";
      delModal.classList.remove("hidden");
      try {
        const res = await apiRequest(`/students/${encodeURIComponent(student.id)}/deletion-impact/`);
        const d = res.data;
        const totalDeps = (d.marks_count || 0) + (d.certificates_count || 0) + (d.notifications_count || 0);
        delImpact.innerHTML =
          totalDeps > 0
            ? `<strong>Warning:</strong> Permanently deleting this student will also permanently delete <strong>${d.marks_count}</strong> mark record(s), <strong>${d.certificates_count}</strong> certificate(s), and <strong>${d.notifications_count}</strong> notification record(s), plus their login account.`
            : "This will permanently delete the student record and their linked login account. This action cannot be undone.";
      } catch {
        delImpact.textContent =
          "This will permanently delete the student record, linked login account, and any related marks or certificates.";
      }
    },
  };
}
