/*RASD - Buildings & Zones Management*/

document.addEventListener("DOMContentLoaded", function () {
    //Check if we are on the Buildings & Zones page
    const addBuildingBtn = document.getElementById("addBuildingBtn");

    if(addBuildingBtn) {

        //Building Modal Elements
        const buildingFormOverlay = document.getElementById("buildingFormOverlay");
        const closeBuildingForm = document.getElementById("closeBuildingForm");
        const cancelBuildingForm = document.getElementById("cancelBuildingForm");

        //Zone Modal Elements
        const addZoneBtn = document.getElementById("addZoneBtn");
        const zoneFormOverlay = document.getElementById("zoneFormOverlay");
        const closeZoneForm = document.getElementById("closeZoneForm");
        const cancelZoneForm = document.getElementById("cancelZoneForm");

        //Open Add Building Modal
        addBuildingBtn.addEventListener("click", function() {
            buildingFormOverlay.hidden = false;
        });

        //Close Add Building Modal
        closeBuildingForm.addEventListener("click", function() {
            buildingFormOverlay.hidden = true;
        });

        cancelBuildingForm.addEventListener("click", function() {
            buildingFormOverlay.hidden = true;
        });

        //Open Add Zone Modal
        addZoneBtn.addEventListener("click", function() {
            zoneFormOverlay.hidden = false;
        });

        //Close Add Zone Modal 
        closeZoneForm.addEventListener("click", function() {
            zoneFormOverlay.hidden = true;
        });

        cancelZoneForm.addEventListener("click", function() {
            zoneFormOverlay.hidden = true;
        });

        //Building Selection - Temporary demo data
        const buildingsData = {
            A: {
                name: "Building A",
                type: "Hospital", 
                location: "Jeddah",
                zones: [
                    {name: "Main Entrance", floor: 0},
                    {name: "Emergency Exit", floor: 0},
                    {name: "First Floor Corridor", floor: 1},
                    {name: "Staircase", floor: 1}
                ]
            },
            B: {
                name: "Building B",
                type: "School",
                location: "Jeddah",
                zones: [
                    {name: "Main Entrance", floor: 0},
                    {name: "Classroom Corridor", floor: 1},
                    {name: "Emergency Exit", floor: 0}
                ]
            },
            C: {
                name: "Building C",
                type: "Hospital",
                location: "Jeddah",
                zones: [
                    {name: "Main Entrance", floor: 0},
                    {name: "Emergency Exit", floor: 0},
                    {name: "Second floor Corridor", floor: 2},
                    {name: "Staircase", floor: 1},
                    {name: "Storage Area", floor: 0}
                ]
            }
        };
        const buildingItems = document.querySelectorAll(".building-item");
        const selectedBuildingName = document.getElementById("selectedBuildingName");
        const selectedBuildingSubtitle = document.getElementById("selectedBuildingSubtitle");        const buildingType = document.getElementById("buildingType");
        const buildingLocation = document.getElementById("buildingLocation");
        const buildingZoneCount = document.getElementById("buildingZoneCount");
        const zonesList = document.getElementById("zonesList");
        function selectBuilding(buildingId) {
            const building = buildingsData[buildingId];
            
            if(!building) {
                return;
            }

            selectedBuildingName.textContent = building.name;
            buildingType.textContent = building.type;
            buildingLocation.textContent = building.location;
            buildingZoneCount.textContent = building.zones.length;

            selectedBuildingSubtitle.textContent = building.type + " · " + building.location;

            zonesList.innerHTML = "";

            building.zones.forEach(function (zone) {
                const zoneItem = document.createElement("div");
                zoneItem.className = "zone-item";

                const zoneName = document.createElement("strong");
                zoneName.textContent = zone.name;

                const zoneFloor = document.createElement("span");
                zoneFloor.textContent = "Floor " + zone.floor;

                zoneItem.appendChild(zoneName);
                zoneItem.appendChild(zoneFloor);
                zonesList.appendChild(zoneItem);
            });
            buildingItems.forEach(function (item) {
                if(item.dataset.building === buildingId) {
                    item.classList.add("selected");
                } else {
                    item.classList.remove("selected");
                }
            });
        }
        buildingItems.forEach(function (item) {
            item.addEventListener("click", function() {
                selectBuilding(item.dataset.building);
            });
        });

        //Search Buildings
        const buildingSearch = document.getElementById("buildingSearch");
        buildingSearch.addEventListener("input", function() {
            const searchText = buildingSearch.value.toLowerCase().trim();
            buildingItems.forEach(function (item) {
                const buildingId = item.dataset.building;
                const building = buildingsData[buildingId];

                if(!building) {
                    return;
                }

                const buildingName = building.name.toLowerCase();

                if(buildingName.includes(searchText)) {
                    item.style.display = "";
                } else {
                    item.style.display = "none";
                }
            });
        });

        //Add Building Form Elements
        const buildingForm = document.getElementById("buildingForm");
        const newBuildingName = document.getElementById("newBuildingName");
        const newBuildingType = document.getElementById("newBuildingType");
        const newBuildingLocation = document.getElementById("newBuildingLocation");
    
       
        // Handle Add Building Form
        buildingForm.addEventListener("submit", function(event) {
            event.preventDefault();

            const name = newBuildingName.value.trim();
            const type = newBuildingType.value;
            const location = newBuildingLocation.value.trim();

            console.log("Building Name:", name);
            console.log("Building Type:", type);
            console.log("Building Location:", location);

        });
 
    }
});

/*RASD - Image Analysis*/

document.addEventListener("DOMContentLoaded", function() {
    const inspectionImage = document.getElementById("inspectionImage");
    const selectedFile = document.getElementById("selectedFile");
    const selectedFileName = document.getElementById("selectedFileName");

    if(inspectionImage) {
        inspectionImage.addEventListener("change", function() {
            const file = inspectionImage.files[0];

            if(file) {
                selectedFile.hidden = false;
                selectedFileName.textContent = file.name;

                //Display the selected image in the preview box
                const previewPlaceholder = document.getElementById("previewPlaceholder");
                const imagePreview = document.getElementById("imagePreview");
                const imageURL = URL.createObjectURL(file);

                imagePreview.src = imageURL;
                imagePreview.hidden = false;
                previewPlaceholder.hidden = true;
            }
        });
    }
});

/*RASD - Building and Zone Selection*/

document.addEventListener("DOMContentLoaded", function() {
    const analysisBuilding = document.getElementById("analysisBuilding");
    const analysisZone = document.getElementById("analysisZone");
    const analysisForm = document.getElementById("analysisForm");
    const analysisStatus = document.getElementById("analysisStatus");
    const summaryStatus = document.getElementById("summaryStatus");

    if(analysisForm && analysisStatus && summaryStatus) {
        analysisForm.addEventListener("submit", function(event) {
            event.preventDefault();

            analysisStatus.textContent = "Awaiting AI Integration";
            summaryStatus.textContent = "Awaiting AI Integration";
        });
    }

    if(analysisBuilding && analysisZone) {
        //Temporary demo zones for each building
        const zonesData = {
            "1": [
                "Main Entrance",
                "Emergency Exit",
                "First Floor Corridor",
                "Staircase"
            ],

            "2": [
                "Main Entrance", 
                "Classroom Corridor",
                "Emergency Exit"
            ],

            "3": [
                "Main Entrance",
                "Emergency Exit", 
                "Second Floor Corridor",
                "Staircase",
                "Storage Area"
            ]
        };

        analysisBuilding.addEventListener("change", function() {
            const buildingId = analysisBuilding.value;

            //Clear previous zones
            analysisZone.innerHTML = '<option value="">Choose an inspection zone</option>';

            if(zonesData[buildingId]) {
                zonesData[buildingId].forEach(function (zoneName) {
                    const option = document.createElement("option");

                    option.value = zoneName;
                    option.textContent = zoneName;

                    analysisZone.appendChild(option);
                });
            }
        });
    }
});