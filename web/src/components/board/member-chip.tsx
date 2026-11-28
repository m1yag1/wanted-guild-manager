import { useDraggable } from "@dnd-kit/core";
import { Shield, Plus, Swords, Check } from "lucide-react";
import type { Member, Role } from "@/api/types";
import { Button } from "@/components/ui/button";
export const roleIcons: Record<Role, typeof Shield> = { Tank: Shield, Healer: Plus, DPS: Swords };
export function MemberContent({ member }: { member: Member }) {
  const Icon = roleIcons[member.role];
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
  selected,
  onSelect,
}: {
  member: Member;
  selected: boolean;
  onSelect: (id: string) => void;
}) {
  const { attributes, listeners, setNodeRef, isDragging } = useDraggable({
    id: member.userId,
    disabled: member.withdrawn,
  });
  return (
    <Button
      ref={setNodeRef}
      variant="ghost"
      className={`member-chip role-${member.role.toLowerCase()} ${member.status === "tentative" ? "tentative" : ""} ${member.withdrawn ? "withdrawn" : ""} ${isDragging ? "opacity-30" : ""}`}
      data-selected={selected}
      aria-label={`${member.name}, ${member.className ?? "No class"}, ${member.role}${member.withdrawn ? ", no longer signed up" : ""}`}
      {...attributes}
      {...listeners}
      aria-pressed={selected}
      onClick={(e) => {
        e.stopPropagation();
        onSelect(member.userId);
      }}
    >
      <MemberContent member={member} />
      {selected && <Check className="ml-auto text-primary" />}
    </Button>
  );
}
