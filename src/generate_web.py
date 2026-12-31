import os
import re
from datetime import timedelta
from os import path, makedirs
from typing import Union

import markdown
from jinja2 import Environment, FileSystemLoader, select_autoescape, Template
from shutil import copytree
import subprocess
import logging

from src.jinja_extensions.color_extension import ColorExtension
from src.texts import TEXTS

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class GenerateWeb:
    def __init__(
        self,
        info: list[dict],
        materials: list[list[str]],
        transcripts: list[list[str]],
        sources: list[Union[str, None]],
        build_dir: str = "build",
        template_dir: path = "templates",
        static_dir: path = "static",
        verbose: bool = False,
        compile_tailwind: bool = False,
    ):

        self.info = info
        self.materials = materials
        self.transcripts = transcripts
        self.sources = sources

        self.static_dir = static_dir
        self.template_dir = template_dir
        self.build_dir = build_dir
        self.verbose = verbose
        self.compile_tailwind = compile_tailwind
        if not path.exists(self.build_dir):
            makedirs(self.build_dir)

        self.env = Environment(
            loader=FileSystemLoader(template_dir),
            autoescape=select_autoescape(["html", "jinja2"]),
            extensions=[ColorExtension],
        )

        self.paths = {
            "/": {"path": "index.html", "showHeader": False, "external": False},
            "Referats": {
                "path": "referats/index.html",
                "link": "referats/",
                "showHeader": True,
                "external": False,
            },
            "Ref": {
                "path": "ref/{}/index.html",
                "link": "ref/{}/",
                "showHeader": False,
                "external": False,
            },
            "RefMaterials": {
                "path": "ref/{}/materials/index.html",
                "link": "ref/{}/materials/",
                "showHeader": False,
                "external": False,
            },
        }

        self.env.globals["paths"] = self.paths

    def generate(self):
        self.copy_static_files()
        for lang in TEXTS:
            refs = self.get_info(lang)
            self.generate_refs_list(lang, refs)
            self.generate_ref_detail(lang, refs)
            self.generate_ref_materials(lang, refs)

        if self.compile_tailwind:
            self.compile_tailwind_css()

    def copy_static_files(self):
        # TODO: not working
        if self.verbose:
            logger.info(
                f"Copying static files from {self.static_dir} to {self.build_dir}"
            )

        if not path.exists(self.static_dir):
            logger.warning(f"Static directory {self.static_dir} does not exist")
            return

        copytree(self.static_dir, self.build_dir, dirs_exist_ok=True)

    def compile_tailwind_css(self):
        if self.verbose:
            logger.info("Compiling tailwindcss")

        try:
            # Assuming that your Tailwind CSS file is `./src/tailwind.css`
            # and you want to output to `./build/tailwind.css`.
            command = "npx tailwindcss -i css/style.css -o build/style.css"
            process = subprocess.Popen(command, shell=True, stdout=subprocess.PIPE)
            process.wait()
            print("Command executed successfully. Exit code:", process.returncode)

        except subprocess.CalledProcessError as e:
            print("An error occurred while executing the command. Error: ", e)

    @staticmethod
    def total_time(films: list[dict], key: str) -> timedelta:
        total = timedelta()
        for film in films:
            hours, minutes, seconds = map(int, film[key].split(":"))
            total += timedelta(hours=hours, minutes=minutes, seconds=seconds)
        return total

    @staticmethod
    def localize(data: dict, lang: str) -> dict:
        """Replace values by their translation (name -> name_en), Czech is the fallback"""
        return {k: data.get(f"{k}_{lang}", v) for k, v in data.items()}

    def get_info(self, lang: str) -> list[dict]:
        refs = []
        for ref in self.info:
            ref = self.localize(ref, lang)
            ref["films"] = [self.localize(f, lang) for f in ref["films"].values()]
            ref["id_name"] = f"{ref['id'][1:]}. {ref['name']}"
            ref["total_time"] = self.total_time(ref["films"], "length")
            ref["speedrun_total_time"] = self.total_time(ref["films"], "speedrun_length")
            refs.append(ref)
        return refs

    def generate_refs_list(self, lang: str, refs: list[dict]):
        films = [film for ref in refs for film in ref["films"]]
        info = {
            "wasted_time": self.total_time(films, "length"),
            "speedrun_wasted_time": self.total_time(films, "speedrun_length"),
        }
        for page in ("Referats", "/"):
            self.render_page(
                "refs.html", self.paths[page]["path"], lang, info=info, refs_info=refs
            )

    def generate_ref_detail(self, lang: str, refs: list[dict]):
        for info in refs:
            self.render_page(
                "refDetail.html", self.paths["Ref"]["path"].format(info["id"]), lang, info=info
            )

    @staticmethod
    def conv_markdown(data: str) -> str:
        return markdown.markdown(data, extensions=["nl2br", "sane_lists"], tab_length=3)

    def generate_ref_materials(self, lang: str, refs: list[dict]):
        for info, source, materials in zip(refs, self.sources, self.materials):
            referats = [
                {
                    "number": number,
                    "words": len(text.split()),
                    # "1419. Johanka..." is a year or a date, not a list item
                    "html": self.conv_markdown(re.sub(r"^(\d{2,})\.", r"\1\\.", text, flags=re.M)),
                }
                for number, text in enumerate(materials, 1)
            ]
            self.render_page(
                "refMaterials.html",
                self.paths["RefMaterials"]["path"].format(info["id"]),
                lang,
                info=info,
                source=source,
                source_html=self.conv_markdown(source) if source else None,
                source_words=len(source.split()) if source else 0,
                referats=referats,
            )

    def render_page(
        self, template_name: Union[str, "Template"], path_render: str, lang: str, **kwargs
    ):
        page_url = path_render.removesuffix("index.html")
        kwargs.update(
            lang=lang, t=TEXTS[lang], root="/" if lang == "cs" else f"/{lang}/", page_url=page_url
        )
        if lang != "cs":
            path_render = path.join(lang, path_render)
        template = self.env.get_template(template_name)
        full_path = os.path.join(self.build_dir, path_render)
        if not path.exists(path.dirname(full_path)):
            makedirs(path.dirname(full_path))
        try:
            with open(full_path, "w") as f:
                if self.verbose:
                    logger.info(f"Generating {path}")
                f.write(template.render(**kwargs))
        except Exception as e:
            logger.error(f"Error while generating {path_render}")
            logger.error(e)
            raise e
