function updateActiveNavigation() {

    const links = Array.from(

        document.querySelectorAll(
            '.sidebar a[href^="#"]'
        )
    );

    const selected = links.find(

        (link) => link.getAttribute("href") ===
            window.location.hash

    ) || links[0];

    for (const link of links) {

        if (link === selected) {

            link.setAttribute(
                "aria-current",
                "location"
            );

        } else {

            link.removeAttribute("aria-current");
        }
    }
}


window.addEventListener(
    "hashchange",
    updateActiveNavigation
);

updateActiveNavigation();