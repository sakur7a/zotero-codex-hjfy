"""Choose a matching CJK emphasis face without touching Latin or math fonts."""
from pathlib import Path


def configure_serif(env, directories):
    def find(*weights):
        for weight in weights:
            for directory in directories:
                face = directory / f"SourceHanSerifCN-{weight}.otf"
                if face.is_file():
                    return str(face)
        return None

    if not env.get("HJFY_CJK_SERIF"):
        regular = find("Regular")
        if not regular:
            return
        env["HJFY_CJK_SERIF"] = regular
    regular = Path(env["HJFY_CJK_SERIF"])
    if regular.name.lower() != "sourcehanserifcn-regular.otf":
        return
    directories = [regular.parent, *directories]
    # A separate Kai fallback looks smaller even at the same point size.
    # Use a subtle weight difference for emphasis, keeping the TeX commands.
    bold = find("Bold")
    emphasis = find("Medium", "SemiBold", "Bold")
    if bold:
        env.setdefault("HJFY_CJK_SERIF_BOLD", bold)
    if emphasis:
        env.setdefault("HJFY_CJK_ITALIC", emphasis)
