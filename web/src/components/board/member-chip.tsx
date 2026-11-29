import { useDraggable } from "@dnd-kit/core";
import { Shield, Plus, Swords, UserX } from "lucide-react";
import type { Member, Role } from "@/api/types";
import { Button } from "@/components/ui/button";
export const roleIcons: Record<Role, typeof Shield> = { Tank: Shield, Healer: Plus, DPS: Swords };
/** The icon for a role, or a crossed-out person for someone with none left. */
export const roleIcon = (role: Role | null) => (role ? roleIcons[role] : UserX);
/** role-tank, role-healer, role-dps, or role-none. */
export const roleClass = (role: Role | null) => `role-${role ? role.toLowerCase() : "none"}`;
export function MemberContent({ member }: { member: Member }) {
  const Icon = roleIcon(member.role);
  return (
    <>
      <Icon size={16} className="role-icon" />
      <span className="member-info">
        <span className="member-name">{member.name}</span>
        <strong className={`member-class ${member.className ? "" : "font-normal"}`}>
          {member.className ?? "No class"}
        </strong>
        {(member.withdrawn || member.status === "tentative") && (
          <span className="member-status">
            {member.withdrawn ? "no longer signed up" : "Tentative"}
          </span>
        )}
      </span>
    </>
  );
}
export function MemberChip({
  member,
  onSelect,
  locked = false,
}: {
  member: Member;
  onSelect: (id: string) => void;
  locked?: boolean;
}) {
  const { attributes, listeners, setNodeRef, isDragging } = useDraggable({
    id: member.userId,
    disabled: member.withdrawn || locked,
  });
  return (
    <Button
      ref={setNodeRef}
      variant="ghost"
      className={`member-chip ${roleClass(member.role)} ${member.status === "tentative" ? "tentative" : ""} ${member.withdrawn ? "withdrawn" : ""} ${isDragging ? "opacity-30" : ""}`}
      aria-label={`${member.name}, ${member.className ?? "No class"}, ${member.role ?? "No role"}${member.withdrawn ? ", no longer signed up" : ""}`}
      {...attributes}
      {...listeners}
      onClick={(e) => {
        e.stopPropagation();
        onSelect(member.userId);
      }}
    >
      <MemberContent member={member} />
    </Button>
  );
}
