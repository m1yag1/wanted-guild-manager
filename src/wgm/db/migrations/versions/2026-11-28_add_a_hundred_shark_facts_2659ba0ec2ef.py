"""add a hundred shark facts

Revision ID: 2659ba0ec2ef
Revises: 84e3257fa8ac
Create Date: 2026-11-28 09:30:07.210744

"""

import warnings
from datetime import UTC, datetime
from uuid import uuid4
from typing import TYPE_CHECKING

import sqlalchemy as sa
from alembic import op
from advanced_alchemy.types import Bool, EncryptedString, EncryptedText, GUID, JsonB, ORA_JSONB, DateTimeUTC, StoredObject, PasswordHash, FernetBackend, TOTPSecret, OneTimeCode
from advanced_alchemy.types.encrypted_string import PGCryptoBackend
from advanced_alchemy.types.password_hash.argon2 import Argon2Hasher
from advanced_alchemy.types.password_hash.passlib import PasslibHasher
from advanced_alchemy.types.password_hash.pwdlib import PwdlibHasher
from sqlalchemy import Text  # noqa: F401


if TYPE_CHECKING:
    from collections.abc import Sequence

__all__ = ("downgrade", "upgrade", "schema_upgrades", "schema_downgrades", "data_upgrades", "data_downgrades")

sa.GUID = GUID
sa.Bool = Bool
sa.DateTimeUTC = DateTimeUTC
sa.JsonB = JsonB
sa.ORA_JSONB = ORA_JSONB
sa.EncryptedString = EncryptedString
sa.EncryptedText = EncryptedText
sa.StoredObject = StoredObject
sa.PasswordHash = PasswordHash
sa.Argon2Hasher = Argon2Hasher
sa.PasslibHasher = PasslibHasher
sa.PwdlibHasher = PwdlibHasher
sa.FernetBackend = FernetBackend
sa.PGCryptoBackend = PGCryptoBackend
sa.TOTPSecret = TOTPSecret
sa.OneTimeCode = OneTimeCode

# revision identifiers, used by Alembic.
revision = '2659ba0ec2ef'
down_revision = '84e3257fa8ac'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=UserWarning)
        with op.get_context().autocommit_block():
            schema_upgrades()
            data_upgrades()

def downgrade() -> None:
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=UserWarning)
        with op.get_context().autocommit_block():
            data_downgrades()
            schema_downgrades()

def schema_upgrades() -> None:
    """schema upgrade migrations go here."""
    pass

def schema_downgrades() -> None:
    """schema downgrade migrations go here."""
    pass

SHARK_FACTS = (
    'Sharks have a "sixth sense" called electroreception, enabled by small, jelly-filled pores on their snouts called the Ampullae of Lorenzini.',
    "A shark's electroreceptive pores let it detect the faint electrical fields created by the heartbeats and muscle twitches of hidden prey.",
    "The jelly in a shark's electricity-sensing pores is keratan sulfate, the most electrically conductive biological material known to science.",
    'Sharks can sense electrical currents as faint as five billionths of a volt, letting them pinpoint prey buried beneath the sand.',
    "Up to two-thirds of a shark's total brain weight is dedicated to processing the sense of smell.",
    'Certain sharks can detect a single drop of blood in one million parts of water, like a teaspoon in an average swimming pool.',
    'Sharks have a "seventh sense" called the lateral line, a canal of fluid-filled pores running along both sides of their body from head to tail.',
    "A shark's lateral line, a row of sensing pores along its sides, picks up the pressure waves and vibrations of struggling prey.",
    'By feeling how their own swimming waves bounce off nearby reefs, sharks build a real-time pressure map of their surroundings.',
    'Sharks have a mirror-like layer behind their retinas called the tapetum lucidum, which boosts their vision in low light and deep water.',
    "A reflective layer behind a shark's retina makes its eyes glow bright green in dark water.",
    'Many predatory sharks have a protective inner eyelid called a nictitating membrane that slides over the eye during feeding strikes.',
    'Because sharks lack hands, they use "test bites" with sensitive tooth nerves to feel and evaluate unfamiliar objects.',
    'Hammerhead sharks have eyes on opposite ends of their wide head, giving them a 360-degree vertical field of view.',
    "A hammerhead's broad head works like a metal detector, sweeping over the ocean floor to find buried stingrays.",
    'Sharks hear through inner ears behind their eyes, filled with fluid and tiny sound-sensitive hairs.',
    'Sharks are especially tuned to low-frequency vibrations, letting them track thrashing or injured prey across vast distances.',
    "Sharks may use electroreception to read the Earth's magnetic field, like an internal compass for long open-ocean migrations.",
    'Deep-sea goblin sharks have a dense cluster of electroreceptive pores on their long snouts to track prey in pitch-black depths.',
    "Taste buds in a shark's mouth and throat judge prey quality, so it spits out bony or non-fatty items after a test bite.",
    'Contrary to the lone-hunter myth, several shark species form social pairs and large hunting packs.',
    'At Fakarava Atoll in French Polynesia, hundreds of reef sharks gather in narrow channels for massive night hunting raids.',
    'Grey reef sharks and whitetip reef sharks hunt together in mixed packs, raising their hunting success.',
    'Whitetip reef sharks flush fish out of tight coral crevices, and grey reef sharks patrolling above snatch the escaping prey.',
    'Grey reef sharks steal fish that whitetip reef sharks chased out of coral hideouts.',
    'Great white sharks near Guadalupe Island form temporary hunting partnerships, patrolling together to find seals more efficiently.',
    'Scientists using acoustic "social tags" found that individual great white sharks choose specific buddies and hang out together for hours.',
    'Great white sharks "eavesdrop" on their neighbors, swimming toward recent seal kills to scavenge leftovers.',
    'Scalloped hammerhead sharks gather in huge schools, swimming together in tight, highly organized groups.',
    'Great white sharks have individual personalities: some associate with up to 16 peers while others prefer to cruise alone.',
    'Thresher sharks work together to herd baitfish into dense balls before launching tail-whip attacks.',
    'Pack-hunting sharks follow simple opportunistic rules rather than rigid hierarchies, so group hunting emerges naturally.',
    'In Australia, individual great white sharks keep showing up at cage-diving sites with the same companions.',
    'Healthy shark numbers in protected reserves lead to complex group hunting rarely seen in overfished areas.',
    "During mating, male sharks grip the female's pectoral fins with their teeth to hold themselves in place.",
    "A great white shark's bite has been estimated at up to 4,000 pounds per square inch.",
    'Shark teeth sit in conveyor-belt rows that move new teeth forward to replace ones that fall out.',
    'Over its lifetime, a single shark can grow and shed tens of thousands of teeth.',
    'The goblin shark has spring-loaded slingshot jaws that catapult forward to grab passing prey.',
    'A goblin shark can push its jaws forward two to nine times farther, relative to its size, than any other shark.',
    'As a goblin shark launches its jaw, a tongue-like cartilage called the basihyal drops down to suck prey in.',
    'The small cookiecutter shark latches onto big prey with suction lips and spins to carve out a perfectly round chunk.',
    "A cookiecutter shark's lower teeth are joined at the base, so the whole bottom row moves as one cutting blade.",
    'When a cookiecutter shark sheds its lower teeth, it swallows the whole row to recycle the calcium.',
    'Cookiecutter shark bites leave round, crater-like wounds on whales, seals, tuna and even submarine sonar domes.',
    'Thresher sharks use their long tail like a whip, slapping schools of fish at high speed to stun them.',
    "The upper lobe of a thresher shark's tail can be as long as the rest of its body.",
    'Shark teeth are specialized: pointed teeth grab slippery fish, serrated blades slice flesh and flat plates crush shells.',
    'Many sharks have pointed gripping teeth in the top jaw and razor-sharp serrated cutting teeth in the bottom jaw.',
    'Great white sharks strike seals from below so fast that they can launch completely out of the water.',
    "The basihyal is a thick cartilage tongue on the floor of a shark's mouth that helps it handle and swallow food.",
    'Nerves at the base of shark teeth give feedback on prey texture and thickness during a strike.',
    "A shark's upper jaw isn't fused to its skull, so it can push forward and open extra wide.",
    "Sharks don't chew: they swallow small prey whole or tear off big chunks by shaking their heads side to side.",
    "Sand tiger shark embryos eat their unborn siblings inside the mother's womb, so only the strongest are born.",
    "Sharks have lived in Earth's oceans for over 400 million years, longer than trees and dinosaurs.",
    "Sharks have survived several of the great mass extinctions in Earth's history.",
    'The Greenland shark is the longest-living vertebrate known, with an estimated lifespan of up to 500 years.',
    'The goblin shark is a "living fossil" from a lineage that has barely changed in about 125 million years.',
    'Instead of fish scales, shark skin is covered in microscopic tooth-like structures called dermal denticles.',
    'The tiny tooth-like scales on shark skin channel water smoothly along its body, cutting drag as it swims.',
    'Stroking shark skin from tail to head feels like sandpaper because the denticles point backward.',
    'Epaulette sharks can walk across shallow reefs using their pectoral and pelvic fins like legs.',
    'Epaulette sharks can survive for hours in warm, oxygen-starved tide pools without brain damage.',
    'Many deep-sea sharks have light-producing organs called photophores along their bellies.',
    "Some sharks glow on their undersides to match the sunlight above, so predators below can't see their silhouette.",
    "The greenish glow of a cookiecutter shark's belly lures big predators within striking distance.",
    'Sharks have no true bones: their skeleton is light, flexible cartilage.',
    'Most sharks are countershaded, with dark backs that blend into the depths and light bellies that blend into the bright surface.',
    'Great whites and makos are warm-bodied, keeping their muscles warmer than the water around them.',
    'The salmon shark can keep its body up to 35°F warmer than the icy sub-arctic waters it lives in.',
    'Warm-bodied sharks use a special network of blood vessels to hold muscle heat, making them faster in cold water.',
    'A great white shark can keep its stomach about 25°F warmer than the surrounding sea.',
    "Shortfin mako sharks are among the ocean's fastest predators, reaching bursts of over 40 miles per hour.",
    'Sharks skip the larval stage: pups are born or hatched as fully formed miniature adults.',
    'Sharks have no swim bladder, so they rely on huge livers full of light oils to stay afloat.',
    "A shark's oily liver can make up 25% of its body weight.",
    'Sand tiger sharks gulp air at the surface and hold it in their stomach to hover in place.',
    'Sharks that live on the seafloor have openings behind their eyes called spiracles to breathe while resting on sand.',
    'A resting bottom-dwelling shark breathes through spiracles behind its eyes, keeping sand and silt out of its mouth.',
    'Many open-ocean sharks must keep swimming with their mouth open to push water over their gills.',
    'Male sharks have paired reproductive organs called claspers, which are modified pelvic fins.',
    'In many shark species, females are larger than males.',
    "A shark's fins each have a job: pectoral fins lift, pelvic and anal fins steady, dorsal fins keep it on track, and the tail drives it forward.",
    "A shark's stiff pectoral fins work like airplane wings, creating lift as it swims.",
    "Some sharks lay leathery egg cases called mermaid's purses, anchored to rocks or seaweed until they hatch.",
    'In some sharks, pups hatch from eggs inside the mother and grow on yolk before being born live.',
    'Some sharks feed their developing pups through a placenta and umbilical cord, much like mammals.',
    'In some species, unborn shark pups feed on extra unfertilized eggs the mother produces.',
    'Sharks keep high levels of urea in their bodies to balance the saltiness of seawater.',
    'Bull sharks can live in fresh water by adjusting their kidneys to hold on to salt.',
    'Bull sharks have been found thousands of miles up the Amazon River and far up the Mississippi.',
    'Bull sharks hunt in murky coastal water, relying on vibrations and their lateral line more than their eyes.',
    'Tiger sharks are roaming hunters that can smell floating carcasses from far across the ocean.',
    'Tiger sharks follow scent trails to dead whales, sea turtles and fish from miles away.',
    'Great white attacks on surfers are usually mistaken identity: from below, a surfboard looks like a seal.',
    'After biting a person, a great white usually lets go once it realizes it bit fiberglass or neoprene instead of fatty seal.',
    'The cookiecutter shark is under 22 inches long, yet attacks animals thousands of times its size.',
    'Goblin sharks live on deep ocean slopes down to 3,000 feet and have never been recorded killing a person.',
    'As top predators, sharks keep ocean food webs in balance by controlling prey populations.',
)
"""Mike's list of shark facts, each one readable on its own. 🦈"""


def _table() -> sa.TableClause:
    return sa.table(
        "shark_fact",
        sa.column("id", sa.GUID(length=16)),
        sa.column("text", sa.String(length=200)),
        sa.column("created_at", sa.DateTimeUTC(timezone=True)),
        sa.column("updated_at", sa.DateTimeUTC(timezone=True)),
    )


def data_upgrades() -> None:
    """Add the facts."""
    now = datetime.now(UTC)
    op.bulk_insert(
        _table(),
        [
            {"id": uuid4(), "text": text, "created_at": now, "updated_at": now}
            for text in SHARK_FACTS
        ],
    )


def data_downgrades() -> None:
    """Remove the facts. Events that showed one lose it (ON DELETE SET NULL)."""
    shark_fact = _table()
    op.execute(shark_fact.delete().where(shark_fact.c.text.in_(SHARK_FACTS)))
